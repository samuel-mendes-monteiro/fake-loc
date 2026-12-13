"""Comando `fakeloc`: confere root, sobe o servidor só em 127.0.0.1 e abre o navegador."""

import argparse
import logging
import os
import socket
import sys
import threading
import time
import webbrowser
from collections.abc import Callable
from pathlib import Path

import httpx
import uvicorn

from fakeloc import __version__
from fakeloc.config import ConfigStore
from fakeloc.geocode import Geocoder
from fakeloc.manager import DeviceManager
from fakeloc.pmd3_backend import Pmd3Backend
from fakeloc.server import create_app

HOST = "127.0.0.1"
STATIC_DIR = Path(__file__).parent / "static"
NOTICE = "Aviso: a localização simulada continua ativa no iPhone até você voltar à real ou reiniciar o iPhone."


def port_is_free(port: int) -> bool:
    with socket.socket() as s:
        try:
            s.bind((HOST, port))
        except OSError:
            return False
    return True


def open_browser_later(url: str) -> None:
    threading.Timer(1.0, webbrowser.open, args=[url]).start()


def watch_parent(pid: int, on_gone: Callable[[], None], interval: float = 1.0) -> None:
    """Chama `on_gone` quando o processo `pid` deixar de existir.

    Usado pelo app do Mac: o app não tem permissão para encerrar um processo root, então é o servidor que
    termina sozinho quando o app fecha (inclusive se ele travar ou for fechado à força).
    """

    def loop() -> None:
        while True:
            time.sleep(interval)
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                print(f"fakeloc: o app (processo {pid}) fechou; encerrando o servidor.", file=sys.stderr, flush=True)
                on_gone()
                return
            except PermissionError:
                pass  # existe, mas é de outro usuário

    threading.Thread(target=loop, name="fakeloc-parent-watch", daemon=True).start()


def stop_server(server: uvicorn.Server, grace: float = 10.0) -> None:
    """Encerra o servidor sem depender de sinal; se o encerramento travar, força a saída depois de `grace` s."""
    server.should_exit = True
    timer = threading.Timer(grace, os._exit, args=[0])
    timer.daemon = True
    timer.start()


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="fakeloc", description="Simula a localização do iPhone por um mapa.")
    parser.add_argument("--port", type=int, help="porta local (padrão: a da config, 8000)")
    parser.add_argument("--udid", help="usar só este iPhone")
    parser.add_argument("--no-browser", action="store_true", help="não abrir o navegador")
    parser.add_argument("--parent-pid", type=int, help=argparse.SUPPRESS)  # usado pelo app do Mac
    parser.add_argument("--version", action="version", version=f"fakeloc {__version__}")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if os.geteuid() != 0:
        print("Rode com sudo: sudo fakeloc", file=sys.stderr)
        return 1

    store = ConfigStore.for_current_user()
    cfg = store.load()
    port = args.port if args.port is not None else cfg.port
    if not port_is_free(port):
        print(f"A porta {port} já está em uso. Use --port.", file=sys.stderr)
        return 1

    manager = DeviceManager(
        Pmd3Backend(),
        pinned_udid=args.udid or cfg.pinned_udid,
        last_applied=cfg.last_applied,
        on_applied=store.set_last_applied,
    )
    app = create_app(manager, store, Geocoder(httpx.AsyncClient()), port=port, static_dir=STATIC_DIR)

    url = f"http://localhost:{port}"
    print(f"fakeloc {__version__} em {url} (Ctrl+C para sair)")
    print(NOTICE)
    if not args.no_browser:
        open_browser_later(url)
    logging.basicConfig(level=logging.WARNING)
    server = uvicorn.Server(uvicorn.Config(app, host=HOST, port=port, log_level="warning"))
    if args.parent_pid is not None:
        print(f"fakeloc: encerra junto com o app (processo {args.parent_pid}).", file=sys.stderr, flush=True)
        watch_parent(args.parent_pid, lambda: stop_server(server))
    server.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
