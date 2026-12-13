"""Traduz exceções do pymobiledevice3 (e do sistema) em FakeLocError com mensagem em português."""

from pymobiledevice3.exceptions import (
    ConnectionFailedError,
    ConnectionTerminatedError,
    DeveloperModeIsNotEnabledError,
    NotPairedError,
    NotTrustedError,
    PairingDialogResponsePendingError,
    PasswordRequiredError,
    UserDeniedPairingError,
)

from fakeloc.models import FakeLocError

NO_DEVICE = FakeLocError("NO_DEVICE", "Conecte o iPhone pelo cabo.")
NOT_READY = FakeLocError("NOT_READY", "Aguarde: conectando ao iPhone.")

_DEV_MODE = "Ative o Modo de Desenvolvedor: Ajustes > Privacidade e Segurança > Modo de Desenvolvedor."
_NOT_TRUSTED = "Desbloqueie o iPhone e toque em Confiar."
_LOCKED = "Desbloqueie o iPhone para continuar."
_DISCONNECTED = "A conexão com o iPhone caiu. Reconectando…"
_UNSUPPORTED = "Esta versão do iOS ainda não é suportada."

# A ordem importa: a primeira classe que casar vence.
_TABLE: list[tuple[tuple[type[BaseException], ...], str, str, str | None]] = [
    ((DeveloperModeIsNotEnabledError,), "DEV_MODE_OFF", _DEV_MODE, "reveal_developer_mode"),
    ((PasswordRequiredError,), "LOCKED", _LOCKED, None),
    (
        (NotTrustedError, NotPairedError, PairingDialogResponsePendingError, UserDeniedPairingError),
        "NOT_TRUSTED",
        _NOT_TRUSTED,
        None,
    ),
    (
        (ConnectionTerminatedError, ConnectionFailedError, ConnectionResetError, BrokenPipeError, TimeoutError),
        "DISCONNECTED",
        _DISCONNECTED,
        None,
    ),
]


def translate(exc: BaseException) -> FakeLocError:
    if isinstance(exc, FakeLocError):
        return exc
    for classes, code, message, action in _TABLE:
        if isinstance(exc, classes):
            return FakeLocError(code, message, action)
    return FakeLocError("UNKNOWN", f"Erro inesperado: {type(exc).__name__}. Veja o terminal para detalhes.")


def unsupported_ios(version: str) -> FakeLocError | None:
    """Erro se a versão for anterior ao iOS 17 ou ilegível; None se for suportada."""
    major = version.split(".", 1)[0]
    if major.isdigit() and int(major) >= 17:
        return None
    return FakeLocError("UNSUPPORTED_IOS", _UNSUPPORTED)
