import asyncio

from fakeloc import pmd3_backend
from fakeloc.pmd3_backend import Pmd3Backend


class FakeCore:
    """Imita o TunneldCore: start() cria as tarefas de monitor, que podem morrer sozinhas."""

    def __init__(self) -> None:
        self.tasks: list[asyncio.Task] = []
        self.starts = 0

    def start(self) -> None:
        self.starts += 1
        self.tasks = [asyncio.create_task(asyncio.sleep(3600), name="monitor-usb-task")]

    def get_tunnel(self, udid):
        return None

    async def close(self) -> None:
        for t in self.tasks:
            t.cancel()


async def test_restarts_dead_usb_monitor(monkeypatch):
    async def no_devices():
        return []

    monkeypatch.setattr(pmd3_backend, "list_devices", no_devices)
    core = FakeCore()
    backend = Pmd3Backend(core_factory=lambda: core)
    await backend.start()
    assert core.starts == 1

    await backend.list_usb_devices()
    assert core.starts == 1  # monitor vivo: nada a fazer

    core.tasks[0].cancel()  # o monitor morre (no Mac real: IORegistryException ao tirar o cabo)
    await asyncio.sleep(0)
    await backend.list_usb_devices()
    assert core.starts == 2
    assert not core.tasks[0].done()
    await backend.close()


async def test_open_session_gives_up_fast_on_dead_tunnel(monkeypatch):
    class Tunnel:
        address, port = "fd00::1", 1234

    class HangingRsd:
        def __init__(self, address):
            pass

        async def __aenter__(self):
            await asyncio.sleep(3600)  # túnel morto: connect() só desiste no timeout do sistema (~75 s)

        async def __aexit__(self, *exc):
            return False

    core = FakeCore()
    core.get_tunnel = lambda udid: Tunnel()
    monkeypatch.setattr(pmd3_backend, "RemoteServiceDiscoveryService", HangingRsd)
    backend = Pmd3Backend(core_factory=lambda: core, rsd_timeout=0.05)
    await backend.start()
    loop = asyncio.get_running_loop()
    started = loop.time()
    try:
        await backend.open_session("U", lambda stage: None)
    except TimeoutError:
        pass
    else:
        raise AssertionError("open_session devia desistir")
    assert loop.time() - started < 1
    await backend.close()
