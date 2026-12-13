import asyncio
import time

import pytest
from pymobiledevice3.exceptions import ConnectionTerminatedError, DeveloperModeIsNotEnabledError

from fakeloc.manager import DeviceManager
from fakeloc.models import DeviceInfo, FakeLocError, Location, State
from fakes import FakeBackend

IPHONE = DeviceInfo("00008120-AAAA", "iPhone de Teste", "iPhone 14 Pro", "27.2.1")
OTHER = DeviceInfo("00008120-BBBB", "Outro iPhone", "iPhone 15", "27.0")
A = Location(-15.7939, -47.8828)
B = Location(-15.7631, -47.8706)
NOT_TRUSTED = FakeLocError("NOT_TRUSTED", "Desbloqueie o iPhone e toque em Confiar.")


async def wait_until(cond, timeout: float = 1.0) -> None:
    deadline = time.monotonic() + timeout
    while not cond():
        if time.monotonic() > deadline:
            raise AssertionError("condição não ocorreu a tempo")
        await asyncio.sleep(0.005)


async def wait_state(mgr: DeviceManager, state: State, timeout: float = 1.0) -> None:
    try:
        await wait_until(lambda: mgr.status().state == state, timeout)
    except AssertionError:
        raise AssertionError(f"esperava {state}, está {mgr.status().state} ({mgr.status().error})") from None


@pytest.fixture
async def make():
    managers: list[DeviceManager] = []
    sleeps: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)
        await asyncio.sleep(0)

    async def _make(backend: FakeBackend, **kw) -> DeviceManager:
        kw.setdefault("poll_interval", 0.01)
        kw.setdefault("sleep", fake_sleep)
        mgr = DeviceManager(backend, **kw)
        mgr.sleeps = sleeps  # acesso dos testes
        managers.append(mgr)
        await mgr.start()
        return mgr

    yield _make
    for mgr in managers:
        await mgr.stop()


async def test_no_device_shows_connect_cable(make):
    mgr = await make(FakeBackend([]))
    await wait_until(lambda: mgr.status().error is not None)
    assert mgr.status().state == State.SEM_APARELHO
    assert mgr.status().error.code == "NO_DEVICE"


async def test_single_device_reaches_ready(make):
    backend = FakeBackend([IPHONE])
    mgr = DeviceManager(backend, poll_interval=0.01)
    q = mgr.subscribe()
    await mgr.start()
    try:
        await wait_state(mgr, State.PRONTO)
        seen = []
        while not q.empty():
            seen.append(q.get_nowait().state)
        assert State.MONTANDO_IMAGEM in seen
        assert mgr.status().device == IPHONE
        assert backend.started
    finally:
        await mgr.stop()


async def test_waits_for_tunnel(make):
    backend = FakeBackend([IPHONE])
    backend.tunnels = {}
    mgr = await make(backend)
    await wait_state(mgr, State.CONECTANDO_TUNEL)
    await asyncio.sleep(0.05)
    assert backend.sessions == []
    backend.tunnels = {IPHONE.udid: "t1"}
    await wait_state(mgr, State.PRONTO)


async def test_slow_tunnel_shows_diagnosis(make):
    backend = FakeBackend([IPHONE])
    backend.tunnels = {}
    backend.diagnosis = NOT_TRUSTED
    mgr = await make(backend, diagnose_after=0.02)
    await wait_state(mgr, State.ERRO)
    assert mgr.status().error.code == "NOT_TRUSTED"
    backend.tunnels = {IPHONE.udid: "t1"}
    await wait_state(mgr, State.PRONTO)
    assert mgr.status().error is None


async def test_tunnel_lost_closes_session(make):
    backend = FakeBackend([IPHONE])
    mgr = await make(backend)
    await wait_state(mgr, State.PRONTO)
    backend.tunnels = {}
    await wait_state(mgr, State.CONECTANDO_TUNEL)
    assert backend.sessions[0].closed


async def test_tunnel_replaced_reopens_and_reapplies(make):
    backend = FakeBackend([IPHONE])
    mgr = await make(backend)
    await wait_state(mgr, State.PRONTO)
    await mgr.set_location(A)
    backend.tunnels = {IPHONE.udid: "t2"}
    await wait_until(lambda: len(backend.sessions) == 2)
    await wait_state(mgr, State.LOCALIZACAO_ATIVA)
    assert backend.sessions[0].closed
    assert backend.sessions[1].calls == [("set", A)]


async def test_hung_set_times_out(make):
    backend = FakeBackend([IPHONE])
    mgr = await make(backend, call_timeout=0.05)
    await wait_state(mgr, State.PRONTO)
    backend.sessions[0].delay = 10
    started = time.monotonic()
    with pytest.raises(FakeLocError) as info:
        await mgr.set_location(A)
    assert info.value.code == "DISCONNECTED"
    assert time.monotonic() - started < 1
    assert mgr.status().location != A


async def test_two_devices_ask_to_choose(make):
    backend = FakeBackend([IPHONE, OTHER])
    mgr = await make(backend)
    await wait_state(mgr, State.ESCOLHENDO_APARELHO)
    assert len(mgr.status().candidates) == 2
    await mgr.choose_device(OTHER.udid)
    await wait_state(mgr, State.PRONTO)
    assert mgr.status().device == OTHER


async def test_choose_unknown_device_raises(make):
    mgr = await make(FakeBackend([IPHONE, OTHER]))
    await wait_state(mgr, State.ESCOLHENDO_APARELHO)
    with pytest.raises(FakeLocError) as info:
        await mgr.choose_device("nao-existe")
    assert info.value.code == "UNKNOWN_DEVICE"


async def test_pinned_udid_ignores_others(make):
    backend = FakeBackend([IPHONE, OTHER])
    mgr = await make(backend, pinned_udid=OTHER.udid)
    await wait_state(mgr, State.PRONTO)
    assert mgr.status().device == OTHER


async def test_ios16_is_unsupported(make):
    old = DeviceInfo("OLD", "iPhone velho", "iPhone 8", "16.7")
    backend = FakeBackend([old])
    mgr = await make(backend)
    await wait_state(mgr, State.ERRO)
    assert mgr.status().error.code == "UNSUPPORTED_IOS"
    await asyncio.sleep(0.05)
    assert backend.sessions == []


async def test_set_location_marks_active(make):
    applied = []
    mgr = await make(FakeBackend([IPHONE]), on_applied=applied.append)
    await wait_state(mgr, State.PRONTO)
    await mgr.set_location(A)
    assert mgr.status().state == State.LOCALIZACAO_ATIVA
    assert mgr.status().location == A
    assert mgr.status().last_applied == A
    assert applied == [A]


async def test_set_before_ready_raises_not_ready(make):
    backend = FakeBackend([])
    mgr = await make(backend)
    with pytest.raises(FakeLocError) as info:
        await mgr.set_location(A)
    assert info.value.code == "NOT_READY"
    assert info.value.message == "Aguarde: conectando ao iPhone."


async def test_failed_set_is_not_active_and_reapplies_last_confirmed(make):
    backend = FakeBackend([IPHONE])
    mgr = DeviceManager(backend, poll_interval=0.01)
    q = mgr.subscribe()
    await mgr.start()
    try:
        await wait_state(mgr, State.PRONTO)
        await mgr.set_location(A)
        backend.sessions[0].fail_next = ConnectionTerminatedError()
        with pytest.raises(FakeLocError) as info:
            await mgr.set_location(B)
        assert info.value.code == "DISCONNECTED"
        await wait_until(lambda: len(backend.sessions) == 2)
        await wait_state(mgr, State.LOCALIZACAO_ATIVA)
        assert backend.sessions[1].calls == [("set", A)]
        seen = []
        while not q.empty():
            seen.append(q.get_nowait().location)
        assert B not in seen
    finally:
        await mgr.stop()


async def test_cable_removed_then_reconnect_reapplies(make):
    backend = FakeBackend([IPHONE])
    mgr = await make(backend)
    await wait_state(mgr, State.PRONTO)
    await mgr.set_location(A)
    backend.devices, backend.tunnels = [], {}
    await wait_state(mgr, State.SEM_APARELHO)
    assert backend.sessions[0].closed
    backend.devices, backend.tunnels = [IPHONE], {IPHONE.udid: "t2"}
    await wait_state(mgr, State.LOCALIZACAO_ATIVA)
    assert backend.sessions[1].calls == [("set", A)]


async def test_clear_returns_to_ready_and_forgets(make):
    applied = []
    backend = FakeBackend([IPHONE])
    mgr = await make(backend, on_applied=applied.append)
    await wait_state(mgr, State.PRONTO)
    await mgr.set_location(A)
    await mgr.clear_location()
    assert mgr.status().state == State.PRONTO
    assert mgr.status().location is None
    assert applied == [A, None]
    backend.tunnels = {IPHONE.udid: "t2"}
    await wait_until(lambda: len(backend.sessions) == 2)
    await wait_state(mgr, State.PRONTO)
    assert backend.sessions[1].calls == []


async def test_backoff_sequence(make):
    backend = FakeBackend([IPHONE])
    backend.open_errors = [ConnectionTerminatedError() for _ in range(5)]
    mgr = await make(backend)
    await wait_state(mgr, State.PRONTO)
    assert mgr.sleeps == [1, 2, 5, 10, 10]


async def test_dev_mode_error_and_reveal(make):
    backend = FakeBackend([IPHONE])
    backend.open_errors = [DeveloperModeIsNotEnabledError()]
    mgr = DeviceManager(backend, poll_interval=0.01, sleep=lambda s: asyncio.sleep(0.2))
    await mgr.start()
    try:
        await wait_state(mgr, State.ERRO)
        assert mgr.status().error.action == "reveal_developer_mode"
        await mgr.reveal_developer_mode()
        assert backend.revealed == [IPHONE.udid]
    finally:
        await mgr.stop()


async def test_concurrent_sets_do_not_interleave(make):
    backend = FakeBackend([IPHONE])
    mgr = await make(backend)
    await wait_state(mgr, State.PRONTO)
    backend.sessions[0].delay = 0.05
    await asyncio.gather(mgr.set_location(A), mgr.set_location(B))
    ev = backend.sessions[0].events
    assert [e[0] for e in ev] == ["start", "end", "start", "end"]
    assert ev[0][2] == ev[1][2] and ev[2][2] == ev[3][2]
    assert mgr.status().location == ev[3][2]


async def test_stop_does_not_clear(make):
    backend = FakeBackend([IPHONE])
    mgr = DeviceManager(backend, poll_interval=0.01)
    await mgr.start()
    await wait_state(mgr, State.PRONTO)
    await mgr.set_location(A)
    await mgr.stop()
    assert ("clear",) not in backend.sessions[0].calls
    assert backend.sessions[0].closed
    assert backend.closed


async def test_reconnect_ignores_stale_tunnel_after_cable_out(make):
    # O TunneldCore continua listando o túnel velho por segundos depois que o cabo sai (docs/spike.md).
    backend = FakeBackend([IPHONE])
    mgr = await make(backend)
    await wait_state(mgr, State.PRONTO)
    backend.devices = []  # cabo fora, túnel "t1" ainda listado
    await wait_state(mgr, State.SEM_APARELHO)
    backend.devices = [IPHONE]  # cabo de volta, ainda com o túnel velho
    await wait_state(mgr, State.CONECTANDO_TUNEL)
    await asyncio.sleep(0.05)
    assert len(backend.sessions) == 1
    backend.tunnels = {IPHONE.udid: "t2"}
    await wait_state(mgr, State.PRONTO)
    assert len(backend.sessions) == 2


async def test_stale_tunnel_is_used_after_grace(make):
    backend = FakeBackend([IPHONE])
    mgr = await make(backend, stale_grace=0.05)
    await wait_state(mgr, State.PRONTO)
    backend.devices = []
    await wait_state(mgr, State.SEM_APARELHO)
    backend.devices = [IPHONE]
    await wait_until(lambda: len(backend.sessions) == 2, timeout=1.0)
    await wait_state(mgr, State.PRONTO)


async def test_switch_device_does_not_carry_location(make):
    # Trocar de iPhone não pode mandar a localização simulada do primeiro para o segundo.
    backend = FakeBackend([IPHONE, OTHER])
    mgr = await make(backend)
    await wait_state(mgr, State.ESCOLHENDO_APARELHO)
    await mgr.choose_device(IPHONE.udid)
    await wait_state(mgr, State.PRONTO)
    await mgr.set_location(A)
    assert mgr.status().state == State.LOCALIZACAO_ATIVA

    await mgr.choose_device(OTHER.udid)
    await wait_until(lambda: mgr.status().device == OTHER and mgr.status().state == State.PRONTO)
    other_session = backend.sessions[-1]
    assert other_session.info == OTHER
    assert not any(c[0] == "set" for c in other_session.calls)
    assert len(mgr.status().candidates) == 2
