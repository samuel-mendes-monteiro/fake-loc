"""Tipos compartilhados entre o DeviceManager, a API e a configuração."""

from dataclasses import asdict, dataclass, field
from enum import StrEnum
from typing import Any


class State(StrEnum):
    SEM_APARELHO = "sem_aparelho"
    ESCOLHENDO_APARELHO = "escolhendo_aparelho"
    CONECTANDO_TUNEL = "conectando_tunel"
    MONTANDO_IMAGEM = "montando_imagem"
    PRONTO = "pronto"
    LOCALIZACAO_ATIVA = "localizacao_ativa"
    ERRO = "erro"


@dataclass(frozen=True)
class Location:
    lat: float
    lon: float


@dataclass(frozen=True)
class DeviceInfo:
    udid: str
    name: str
    model: str
    ios_version: str


@dataclass(frozen=True)
class Favorite:
    id: str
    name: str
    lat: float
    lon: float


class FakeLocError(Exception):
    """Erro já traduzido para o usuário: código estável, mensagem em português e ação opcional."""

    def __init__(self, code: str, message: str, action: str | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.action = action

    def to_json(self) -> dict[str, Any]:
        return {"code": self.code, "message": self.message, "action": self.action}

    def __eq__(self, other: object) -> bool:
        return isinstance(other, FakeLocError) and (self.code, self.message, self.action) == (
            other.code,
            other.message,
            other.action,
        )

    def __hash__(self) -> int:
        return hash((self.code, self.message, self.action))


@dataclass
class Status:
    state: State
    device: DeviceInfo | None = None
    location: Location | None = None
    error: FakeLocError | None = None
    candidates: list[DeviceInfo] = field(default_factory=list)
    last_applied: Location | None = None

    def to_json(self) -> dict[str, Any]:
        return {
            "state": self.state.value,
            "device": asdict(self.device) if self.device else None,
            "location": asdict(self.location) if self.location else None,
            "error": self.error.to_json() if self.error else None,
            "candidates": [asdict(d) for d in self.candidates],
            "last_applied": asdict(self.last_applied) if self.last_applied else None,
        }
