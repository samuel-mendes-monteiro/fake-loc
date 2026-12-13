import pytest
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

from fakeloc.errors import NO_DEVICE, NOT_READY, translate, unsupported_ios
from fakeloc.models import FakeLocError


@pytest.mark.parametrize(
    "exc,code,message",
    [
        (
            DeveloperModeIsNotEnabledError(),
            "DEV_MODE_OFF",
            "Ative o Modo de Desenvolvedor: Ajustes > Privacidade e Segurança > Modo de Desenvolvedor.",
        ),
        (NotTrustedError(), "NOT_TRUSTED", "Desbloqueie o iPhone e toque em Confiar."),
        (NotPairedError(), "NOT_TRUSTED", "Desbloqueie o iPhone e toque em Confiar."),
        (PairingDialogResponsePendingError(), "NOT_TRUSTED", "Desbloqueie o iPhone e toque em Confiar."),
        (UserDeniedPairingError(), "NOT_TRUSTED", "Desbloqueie o iPhone e toque em Confiar."),
        (PasswordRequiredError(), "LOCKED", "Desbloqueie o iPhone para continuar."),
        (ConnectionTerminatedError(), "DISCONNECTED", "A conexão com o iPhone caiu. Reconectando…"),
        (ConnectionFailedError(), "DISCONNECTED", "A conexão com o iPhone caiu. Reconectando…"),
        (ConnectionResetError(), "DISCONNECTED", "A conexão com o iPhone caiu. Reconectando…"),
        (BrokenPipeError(), "DISCONNECTED", "A conexão com o iPhone caiu. Reconectando…"),
        (TimeoutError(), "DISCONNECTED", "A conexão com o iPhone caiu. Reconectando…"),
        (RuntimeError("x"), "UNKNOWN", "Erro inesperado: RuntimeError. Veja o terminal para detalhes."),
    ],
)
def test_translate(exc, code, message):
    e = translate(exc)
    assert (e.code, e.message) == (code, message)


def test_dev_mode_has_action():
    e = translate(DeveloperModeIsNotEnabledError())
    assert e.action == "reveal_developer_mode"
    assert e.message.startswith("Ative o Modo de Desenvolvedor")


def test_unknown_never_leaks_traceback():
    e = translate(RuntimeError("segredo\nTraceback"))
    assert e.code == "UNKNOWN" and "Traceback" not in e.message and "RuntimeError" in e.message


def test_fakeloc_error_passes_through():
    original = FakeLocError("X", "y")
    assert translate(original) is original


def test_constants():
    assert (NO_DEVICE.code, NO_DEVICE.message) == ("NO_DEVICE", "Conecte o iPhone pelo cabo.")
    assert (NOT_READY.code, NOT_READY.message) == ("NOT_READY", "Aguarde: conectando ao iPhone.")


@pytest.mark.parametrize("v,unsupported", [("16.7.10", True), ("17.0", False), ("27.2.1", False), ("", True), ("x", True)])
def test_unsupported_ios(v, unsupported):
    result = unsupported_ios(v)
    assert (result is not None) == unsupported
    if result is not None:
        assert (result.code, result.message) == ("UNSUPPORTED_IOS", "Esta versão do iOS ainda não é suportada.")
