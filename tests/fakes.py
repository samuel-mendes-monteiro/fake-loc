"""Aparelho falso para testar o DeviceManager sem iPhone."""

import asyncio
from collections.abc import Callable

from fakeloc.backend import Stage
from fakeloc.models import DeviceInfo, FakeLocError, Location


class FakeSession:
    def __init__(self, info: DeviceInfo) -> None:
        self.info = info
        self.calls: list[tuple] = []
        self.events: list[tuple] = []  # ("start"|"end", op, arg) para checar intercalação
        self.fail_next: BaseException | None = None
        self.delay: float = 0.0
        self.closed = False

    async def _op(self, op: str, arg: Location | None) -> None:
        self.events.append(("start", op, arg))
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.fail_next is not None:
            exc, self.fail_next = self.fail_next, None
            raise exc
        self.events.append(("end", op, arg))
        self.calls.append((op, arg) if arg is not None else (op,))

    async def set_location(self, loc: Location) -> None:
        await self._op("set", loc)

    async def clear_location(self) -> None:
        await self._op("clear", None)

    async def close(self) -> None:
        self.closed = True


class FakeBackend:
    def __init__(self, devices: list[DeviceInfo]) -> None:
        self.devices = list(devices)
        self.tunnels: dict[str, str] = {d.udid: "t1" for d in devices}
        self.diagnosis: FakeLocError | None = None
        self.open_errors: list[BaseException] = []
        self.sessions: list[FakeSession] = []
        self.revealed: list[str] = []
        self.started = False
        self.closed = False

    async def start(self) -> None:
        self.started = True

    async def close(self) -> None:
        self.closed = True

    async def list_usb_devices(self) -> list[DeviceInfo]:
        return list(self.devices)

    def tunnel_id(self, udid: str) -> str | None:
        return self.tunnels.get(udid)

    async def diagnose(self, udid: str) -> FakeLocError | None:
        return self.diagnosis

    async def open_session(self, udid: str, on_stage: Callable[[Stage], None]) -> FakeSession:
        await asyncio.sleep(0)
        if self.open_errors:
            raise self.open_errors.pop(0)
        on_stage("mount")
        await asyncio.sleep(0)
        info = next(d for d in self.devices if d.udid == udid)
        session = FakeSession(info)
        self.sessions.append(session)
        return session

    async def reveal_developer_mode(self, udid: str) -> None:
        self.revealed.append(udid)
