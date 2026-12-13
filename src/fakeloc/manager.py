"""DeviceManager: máquina de estados que mantém a conexão com o iPhone e aplica a localização."""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Sequence
from contextlib import suppress
from dataclasses import replace

from fakeloc.backend import DeviceBackend, DeviceSession, Stage
from fakeloc.errors import NO_DEVICE, NOT_READY, translate, unsupported_ios
from fakeloc.models import DeviceInfo, FakeLocError, Location, State, Status

logger = logging.getLogger(__name__)

_READY = (State.PRONTO, State.LOCALIZACAO_ATIVA)
QUEUE_SIZE = 100


class DeviceManager:
    def __init__(
        self,
        backend: DeviceBackend,
        *,
        pinned_udid: str | None = None,
        last_applied: Location | None = None,
        on_applied: Callable[[Location | None], None] = lambda _: None,
        poll_interval: float = 1.0,
        diagnose_after: float = 5.0,
        call_timeout: float = 3.0,
        open_timeout: float = 120.0,
        stale_grace: float = 15.0,
        backoff: Sequence[float] = (1, 2, 5, 10),
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._backend = backend
        self._pinned = pinned_udid
        self._on_applied = on_applied
        self._poll_interval = poll_interval
        self._diagnose_after = diagnose_after
        self._call_timeout = call_timeout
        self._open_timeout = open_timeout
        self._stale_grace = stale_grace
        self._backoff = list(backoff)
        self._sleep = sleep

        self._status = Status(State.SEM_APARELHO, last_applied=last_applied)
        self._queues: list[asyncio.Queue[Status]] = []
        self._lock = asyncio.Lock()
        self._task: asyncio.Task[None] | None = None

        self._chosen: str | None = None
        self._session: DeviceSession | None = None
        self._session_tunnel: str | None = None
        self._desired: Location | None = None
        self._failures = 0
        self._waiting_since: float | None = None
        self._diagnosed = False
        # (udid, túnel, quando): túnel que existia quando o cabo saiu; o TunneldCore ainda o lista por
        # alguns segundos depois (docs/spike.md), e conectar nele trava até o timeout do sistema.
        self._stale: tuple[str, str | None, float] | None = None

    # ---------- API pública ----------

    async def start(self) -> None:
        await self._backend.start()
        self._task = asyncio.create_task(self._supervise(), name="fakeloc-supervisor")

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with suppress(asyncio.CancelledError):
                await self._task
            self._task = None
        await self._drop_session()
        with suppress(Exception):
            await self._backend.close()

    def status(self) -> Status:
        return self._status

    def subscribe(self) -> asyncio.Queue[Status]:
        q: asyncio.Queue[Status] = asyncio.Queue(maxsize=QUEUE_SIZE)
        self._queues.append(q)
        return q

    def unsubscribe(self, q: asyncio.Queue[Status]) -> None:
        with suppress(ValueError):
            self._queues.remove(q)

    async def set_location(self, loc: Location) -> None:
        await self._run_on_device(lambda s: s.set_location(loc), loc)

    async def clear_location(self) -> None:
        await self._run_on_device(lambda s: s.clear_location(), None)

    async def choose_device(self, udid: str) -> None:
        if udid not in {d.udid for d in self._status.candidates}:
            raise FakeLocError("UNKNOWN_DEVICE", "Esse iPhone não está mais conectado.")
        current = self._status.device.udid if self._status.device is not None else None
        if current is not None and current != udid:
            # a localização escolhida era para o outro iPhone: não reaplicar neste
            self._desired = None
        self._chosen = udid

    async def reveal_developer_mode(self) -> None:
        device = self._status.device
        if device is None:
            raise NOT_READY
        try:
            await asyncio.wait_for(self._backend.reveal_developer_mode(device.udid), self._call_timeout)
        except Exception as exc:
            raise translate(exc) from exc

    # ---------- comandos ----------

    async def _run_on_device(self, op: Callable[[DeviceSession], Awaitable[None]], new: Location | None) -> None:
        if self._status.state not in _READY or self._session is None:
            raise NOT_READY
        async with self._lock:
            session = self._session
            if self._status.state not in _READY or session is None:
                raise NOT_READY
            try:
                await asyncio.wait_for(op(session), self._call_timeout)
            except Exception as exc:
                err = translate(exc)
                logger.warning("comando falhou: %r", exc)
                await self._drop_session()
                self._publish(state=State.CONECTANDO_TUNEL, location=None, error=err)
                raise err from exc
            self._desired = new
            self._on_applied(new)
            if new is None:
                self._publish(state=State.PRONTO, location=None, error=None, last_applied=None)
            else:
                self._publish(state=State.LOCALIZACAO_ATIVA, location=new, error=None, last_applied=new)

    # ---------- supervisão ----------

    async def _supervise(self) -> None:
        while True:
            try:
                await self._tick()
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # a supervisão nunca pode morrer
                logger.exception("erro na supervisão")
                self._publish(state=State.ERRO, error=translate(exc))
            await asyncio.sleep(self._poll_interval)

    async def _tick(self) -> None:
        devices = await asyncio.wait_for(self._backend.list_usb_devices(), self._call_timeout)
        if self._pinned is not None:
            devices = [d for d in devices if d.udid == self._pinned]

        self._remember_stale_tunnel(devices)
        device = self._pick(devices)
        current = self._session.info.udid if self._session is not None else None
        if self._session is not None and (device is None or device.udid != current):
            await self._drop_session()

        if not devices:
            self._reset_wait()
            self._publish(state=State.SEM_APARELHO, device=None, location=None, error=NO_DEVICE, candidates=[])
            return
        if device is None:
            self._reset_wait()
            self._publish(
                state=State.ESCOLHENDO_APARELHO, device=None, location=None, error=None, candidates=devices
            )
            return

        unsupported = unsupported_ios(device.ios_version)
        if unsupported is not None:
            self._publish(state=State.ERRO, device=device, location=None, error=unsupported, candidates=devices)
            return

        tunnel = self._fresh_tunnel(device.udid)
        if self._session is not None:
            if tunnel == self._session_tunnel:
                return
            await self._drop_session()

        if tunnel is None:
            await self._wait_for_tunnel(device, devices)
            return
        self._reset_wait()
        await self._open(device, devices, tunnel)

    def _remember_stale_tunnel(self, devices: list[DeviceInfo]) -> None:
        tracked = self._status.device
        if tracked is None or any(d.udid == tracked.udid for d in devices):
            return
        tunnel = self._session_tunnel or self._backend.tunnel_id(tracked.udid)
        self._stale = (tracked.udid, tunnel, time.monotonic())

    def _fresh_tunnel(self, udid: str) -> str | None:
        tunnel = self._backend.tunnel_id(udid)
        if self._stale is None:
            return tunnel
        stale_udid, stale_tunnel, since = self._stale
        if stale_udid == udid and tunnel == stale_tunnel and time.monotonic() - since < self._stale_grace:
            return None  # ainda é o túnel de antes de o cabo sair: espera o novo
        if stale_udid == udid:
            self._stale = None
        return tunnel

    def _pick(self, devices: list[DeviceInfo]) -> DeviceInfo | None:
        by_udid = {d.udid: d for d in devices}
        if self._chosen in by_udid:
            return by_udid[self._chosen]
        if len(devices) == 1:
            return devices[0]
        return None

    async def _wait_for_tunnel(self, device: DeviceInfo, devices: list[DeviceInfo]) -> None:
        now = time.monotonic()
        if self._waiting_since is None:
            self._waiting_since = now
        if not self._diagnosed and now - self._waiting_since >= self._diagnose_after:
            self._diagnosed = True
            try:
                problem = await asyncio.wait_for(self._backend.diagnose(device.udid), self._call_timeout)
            except Exception as exc:  # noqa: BLE001
                problem = translate(exc)
            if problem is not None:
                self._publish(state=State.ERRO, device=device, location=None, error=problem, candidates=devices)
                return
        if self._status.state == State.ERRO and self._diagnosed and self._status.device == device:
            return  # mantém o diagnóstico na tela enquanto o túnel não sobe
        error = self._status.error if self._status.error and self._status.error.code == "DISCONNECTED" else None
        self._publish(state=State.CONECTANDO_TUNEL, device=device, location=None, error=error, candidates=devices)

    def _reset_wait(self) -> None:
        self._waiting_since = None
        self._diagnosed = False

    async def _open(self, device: DeviceInfo, devices: list[DeviceInfo], tunnel: str) -> None:
        def on_stage(stage: Stage) -> None:
            if stage == "mount":
                self._publish(state=State.MONTANDO_IMAGEM, device=device, location=None, candidates=devices)

        error = self._status.error if self._status.error and self._status.error.code == "DISCONNECTED" else None
        self._publish(state=State.CONECTANDO_TUNEL, device=device, location=None, error=error, candidates=devices)
        async with self._lock:
            try:
                session = await asyncio.wait_for(self._backend.open_session(device.udid, on_stage), self._open_timeout)
            except Exception as exc:  # noqa: BLE001
                logger.warning("falha ao abrir sessão: %r", exc)
                self._publish(state=State.ERRO, device=device, location=None, error=translate(exc), candidates=devices)
                delay = self._backoff[min(self._failures, len(self._backoff) - 1)]
                self._failures += 1
                failed = True
            else:
                failed = False
                self._failures = 0
                self._session, self._session_tunnel = session, tunnel
                if self._desired is None:
                    self._publish(state=State.PRONTO, device=device, location=None, error=None, candidates=devices)
                else:
                    try:
                        await asyncio.wait_for(session.set_location(self._desired), self._call_timeout)
                    except Exception as exc:  # noqa: BLE001
                        logger.warning("falha ao reaplicar localização: %r", exc)
                        await self._drop_session()
                        self._publish(
                            state=State.ERRO, device=device, location=None, error=translate(exc), candidates=devices
                        )
                        return
                    self._publish(
                        state=State.LOCALIZACAO_ATIVA,
                        device=device,
                        location=self._desired,
                        error=None,
                        candidates=devices,
                    )
        if failed:
            await self._sleep(delay)

    async def _drop_session(self) -> None:
        session, self._session, self._session_tunnel = self._session, None, None
        if session is not None:
            with suppress(Exception):
                await asyncio.wait_for(session.close(), self._call_timeout)

    # ---------- publicação ----------

    def _publish(self, **changes) -> None:
        new = replace(self._status, **changes)
        if new == self._status:
            return
        self._status = new
        for q in self._queues:
            if q.full():
                with suppress(asyncio.QueueEmpty):
                    q.get_nowait()
            q.put_nowait(new)
