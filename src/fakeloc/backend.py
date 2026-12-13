"""Contrato entre o DeviceManager e quem fala com o iPhone (pymobiledevice3 de verdade ou o falso dos testes)."""

from collections.abc import Callable
from typing import Literal, Protocol

from fakeloc.models import DeviceInfo, FakeLocError, Location

Stage = Literal["mount"]


class DeviceSession(Protocol):
    info: DeviceInfo

    async def set_location(self, loc: Location) -> None: ...

    async def clear_location(self) -> None: ...

    async def close(self) -> None: ...


class DeviceBackend(Protocol):
    async def start(self) -> None:
        """Sobe o que mantém os túneis (o TunneldCore, no backend real)."""

    async def close(self) -> None: ...

    async def list_usb_devices(self) -> list[DeviceInfo]: ...

    def tunnel_id(self, udid: str) -> str | None:
        """Identificador do túnel atual para o aparelho (o endereço), ou None se não houver."""

    async def diagnose(self, udid: str) -> FakeLocError | None:
        """Explica por que o túnel não sobe, ou None se não achar motivo."""

    async def open_session(self, udid: str, on_stage: Callable[[Stage], None]) -> DeviceSession:
        """Abre RSD, monta a imagem e abre o canal de localização sobre o túnel existente."""

    async def reveal_developer_mode(self, udid: str) -> None: ...
