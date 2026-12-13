"""Servidor de demonstração com um iPhone falso, para gerar a imagem do README sem dados reais.

Uso: .venv/bin/python scripts/demo_server.py  (abre em http://localhost:8766, sem sudo e sem iPhone)
"""

import sys
import tempfile
from pathlib import Path

import httpx
import uvicorn

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))

from fakeloc.config import ConfigStore
from fakeloc.geocode import Geocoder
from fakeloc.manager import DeviceManager
from fakeloc.models import DeviceInfo, Location
from fakeloc.server import create_app
from fakes import FakeBackend

PORT = 8766


def main() -> None:
    store = ConfigStore(Path(tempfile.mkdtemp()) / "config.json", None)
    store.add_favorite("Avenida Paulista", -23.56138, -46.65588)
    store.add_favorite("Cristo Redentor", -22.95192, -43.21049)
    store.add_favorite("Praça dos Três Poderes", -15.80000, -47.86100)
    demo = DeviceInfo("DEMO", "iPhone", "iPhone 15 Pro", "18.2")
    manager = DeviceManager(
        FakeBackend([demo]),
        pinned_udid=None,
        last_applied=Location(-23.56138, -46.65588),
        on_applied=store.set_last_applied,
    )
    app = create_app(manager, store, Geocoder(httpx.AsyncClient()), port=PORT, static_dir=ROOT / "src/fakeloc/static")
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")


if __name__ == "__main__":
    main()
