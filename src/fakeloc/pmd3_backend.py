"""Backend real: usa o pymobiledevice3 (https://github.com/doronz88/pymobiledevice3) como biblioteca.

O TunneldCore do pymobiledevice3 roda dentro do processo só com o monitor USB-NCM (só cabo):
ele detecta o iPhone, cria o túnel e o recria quando o cabo volta. Aqui só abrimos RSD, montamos
a imagem de desenvolvedor e mantemos o canal de localização em cima do túnel que ele mantém.
"""

import asyncio
import logging
from collections.abc import Callable
from contextlib import AsyncExitStack

from pymobiledevice3.exceptions import AlreadyMountedError
from pymobiledevice3.lockdown import create_using_usbmux
from pymobiledevice3.remote.common import TunnelProtocol
from pymobiledevice3.remote.remote_service_discovery import RemoteServiceDiscoveryService
from pymobiledevice3.services.amfi import AmfiService
from pymobiledevice3.services.dvt.instruments.dvt_provider import DvtProvider
from pymobiledevice3.services.dvt.instruments.location_simulation import LocationSimulation
from pymobiledevice3.services.mobile_image_mounter import auto_mount
from pymobiledevice3.tunneld.server import TunneldCore
from pymobiledevice3.usbmux import list_devices

from fakeloc.backend import Stage
from fakeloc.errors import translate
from fakeloc.models import DeviceInfo, FakeLocError, Location

logger = logging.getLogger(__name__)

UNTRUSTED_NAME = "iPhone (não confiado)"


def make_core() -> TunneldCore:
    """Só cabo: nada de Wi-Fi, mobdev2 ou usbmux (que também pega aparelhos de rede). Ver docs/spike.md."""
    return TunneldCore(
        protocol=TunnelProtocol.TCP,
        wifi_monitor=False,
        mobdev2_monitor=False,
        usbmux_monitor=False,
        usb_monitor=True,
    )


class Pmd3Session:
    def __init__(self, info: DeviceInfo, stack: AsyncExitStack, location: LocationSimulation) -> None:
        self.info = info
        self._stack = stack
        self._location = location

    async def set_location(self, loc: Location) -> None:
        await self._location.set(loc.lat, loc.lon)

    async def clear_location(self) -> None:
        await self._location.clear()

    async def close(self) -> None:
        await self._stack.aclose()


class Pmd3Backend:
    def __init__(self, core_factory: Callable[[], TunneldCore] = make_core, rsd_timeout: float = 5.0) -> None:
        self._core_factory = core_factory
        self._rsd_timeout = rsd_timeout  # túnel morto faz o connect esperar o timeout do sistema (~75 s)
        self._core: TunneldCore | None = None
        self._info_cache: dict[str, DeviceInfo] = {}

    async def start(self) -> None:
        self._core = self._core_factory()
        self._core.start()

    async def close(self) -> None:
        if self._core is not None:
            await self._core.close()
            self._core = None

    def _ensure_monitor(self) -> None:
        """Reinicia o monitor do TunneldCore se ele morreu.

        No macOS, tirar o cabo pode fazer `monitor_usb_task` morrer com IORegistryException
        (pymobiledevice3 11.75.0); sem ele, nenhum túnel é recriado. Ver docs/pymobiledevice3.md.
        """
        if self._core is not None and any(t.done() for t in self._core.tasks):
            logger.warning("monitor USB do TunneldCore parou; reiniciando")
            self._core.start()

    async def list_usb_devices(self) -> list[DeviceInfo]:
        self._ensure_monitor()
        serials = [d.serial for d in await list_devices() if d.is_usb]
        self._info_cache = {s: i for s, i in self._info_cache.items() if s in serials}
        result = []
        for serial in serials:
            info = self._info_cache.get(serial)
            if info is None:
                info = await self._read_info(serial)
                if info.name != UNTRUSTED_NAME:
                    self._info_cache[serial] = info  # não confiado: tenta ler de novo no próximo ciclo
            result.append(info)
        return result

    async def _read_info(self, serial: str) -> DeviceInfo:
        try:
            async with await create_using_usbmux(serial=serial, connection_type="USB", autopair=False) as lockdown:
                info = lockdown.short_info
                return DeviceInfo(
                    udid=serial,
                    name=info.get("DeviceName") or "iPhone",
                    model=lockdown.display_name or info.get("ProductType") or "iPhone",
                    ios_version=lockdown.product_version,
                )
        except Exception as exc:  # noqa: BLE001 - aparelho não confiado ainda aparece na lista
            logger.info("não deu para ler %s: %r", serial, exc)
            # versão "17" para não ser barrado como iOS antigo antes de sabermos a real
            return DeviceInfo(udid=serial, name=UNTRUSTED_NAME, model="iPhone", ios_version="17")

    def tunnel_id(self, udid: str) -> str | None:
        if self._core is None:
            return None
        tun = self._core.get_tunnel(udid)
        return tun.address if tun is not None else None

    async def diagnose(self, udid: str) -> FakeLocError | None:
        try:
            async with await create_using_usbmux(serial=udid, connection_type="USB", autopair=True):
                return None
        except Exception as exc:  # noqa: BLE001
            return translate(exc)

    async def open_session(self, udid: str, on_stage: Callable[[Stage], None]) -> Pmd3Session:
        assert self._core is not None, "start() antes de open_session()"
        tun = self._core.get_tunnel(udid)
        if tun is None:
            raise ConnectionError("túnel sumiu antes de abrir a sessão")
        stack = AsyncExitStack()
        try:
            rsd = await asyncio.wait_for(
                stack.enter_async_context(RemoteServiceDiscoveryService((tun.address, tun.port))), self._rsd_timeout
            )
            on_stage("mount")
            try:
                await auto_mount(rsd)
            except AlreadyMountedError:
                pass
            dvt = await stack.enter_async_context(DvtProvider(rsd))
            location = await stack.enter_async_context(LocationSimulation(dvt))
        except BaseException:
            await stack.aclose()
            raise
        return Pmd3Session(self._info_cache.get(udid) or await self._read_info(udid), stack, location)

    async def reveal_developer_mode(self, udid: str) -> None:
        async with await create_using_usbmux(serial=udid, connection_type="USB") as lockdown:
            await AmfiService(lockdown).reveal_developer_mode_option_in_ui()
