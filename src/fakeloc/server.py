"""API HTTP + WebSocket do Fake Loc. Só para 127.0.0.1, e só aceita comandos vindos da própria página."""

import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from dataclasses import asdict
from pathlib import Path
from typing import Annotated, Protocol

from fastapi import FastAPI, Request, WebSocket, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StringConstraints
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.websockets import WebSocketDisconnect

from fakeloc.config import ConfigStore
from fakeloc.geocode import Place
from fakeloc.manager import DeviceManager
from fakeloc.models import FakeLocError, Location

ALLOWED_HOSTS = ["localhost", "127.0.0.1"]
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
DEV_ORIGIN = "http://localhost:5173"  # servidor do Vite, só com FAKELOC_DEV=1

_HTTP_STATUS = {"NOT_READY": 409, "UNKNOWN_DEVICE": 404, "NOT_FOUND": 404, "SEARCH_FAILED": 502}
NOT_FOUND = FakeLocError("NOT_FOUND", "Favorito não encontrado.")
FORBIDDEN = FakeLocError("FORBIDDEN_ORIGIN", "Pedido recusado: ele não veio da página do Fake Loc.")


class Searcher(Protocol):
    async def search(self, q: str, limit: int = 5) -> list[Place]: ...


Lat = Annotated[float, Field(ge=-90, le=90, allow_inf_nan=False)]
Lon = Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]


class LocationIn(BaseModel):
    lat: Lat
    lon: Lon


class DeviceIn(BaseModel):
    udid: str


class FavoriteIn(BaseModel):
    name: Name
    lat: Lat
    lon: Lon


class RenameIn(BaseModel):
    name: Name


def allowed_origins(port: int) -> set[str]:
    origins = {f"http://localhost:{port}", f"http://127.0.0.1:{port}"}
    if os.environ.get("FAKELOC_DEV") == "1":
        origins.add(DEV_ORIGIN)
    return origins


def _error(err: FakeLocError, code: int | None = None) -> JSONResponse:
    return JSONResponse(err.to_json(), status_code=code or _HTTP_STATUS.get(err.code, 503))


def create_app(
    manager: DeviceManager, store: ConfigStore, geocoder: Searcher, *, port: int, static_dir: Path
) -> FastAPI:
    origins = allowed_origins(port)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        await manager.start()
        try:
            yield
        finally:
            await manager.stop()

    app = FastAPI(title="fakeloc", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def check_origin(request: Request, call_next):
        if request.method in UNSAFE_METHODS and request.headers.get("origin") not in origins:
            return _error(FORBIDDEN, 403)
        return await call_next(request)

    # adicionado por último = roda primeiro: Host errado nem chega na checagem de origem
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=ALLOWED_HOSTS)

    @app.exception_handler(FakeLocError)
    async def fakeloc_error(request: Request, exc: FakeLocError) -> JSONResponse:
        return _error(exc)

    @app.exception_handler(RequestValidationError)
    async def invalid_input(request: Request, exc: RequestValidationError) -> JSONResponse:
        return _error(FakeLocError("INVALID_INPUT", "Dados inválidos."), 422)

    @app.get("/api/status")
    async def get_status() -> dict:
        return manager.status().to_json()

    @app.post("/api/location")
    async def set_location(body: LocationIn) -> dict:
        await manager.set_location(Location(body.lat, body.lon))
        return manager.status().to_json()

    @app.delete("/api/location")
    async def clear_location() -> dict:
        await manager.clear_location()
        return manager.status().to_json()

    @app.post("/api/device")
    async def choose_device(body: DeviceIn) -> dict:
        await manager.choose_device(body.udid)
        return manager.status().to_json()

    @app.post("/api/device/reveal-developer-mode", status_code=status.HTTP_204_NO_CONTENT)
    async def reveal_developer_mode() -> Response:
        await manager.reveal_developer_mode()
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @app.get("/api/favorites")
    async def list_favorites() -> list[dict]:
        return [asdict(f) for f in store.load().favorites]

    @app.post("/api/favorites", status_code=status.HTTP_201_CREATED)
    async def add_favorite(body: FavoriteIn) -> dict:
        return asdict(store.add_favorite(body.name, body.lat, body.lon))

    @app.patch("/api/favorites/{fav_id}")
    async def rename_favorite(fav_id: str, body: RenameIn) -> dict:
        try:
            return asdict(store.rename_favorite(fav_id, body.name))
        except KeyError:
            raise NOT_FOUND from None

    @app.delete("/api/favorites/{fav_id}", status_code=status.HTTP_204_NO_CONTENT)
    async def remove_favorite(fav_id: str) -> Response:
        try:
            store.remove_favorite(fav_id)
        except KeyError:
            raise NOT_FOUND from None
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @app.get("/api/search")
    async def search(q: str = "") -> list[dict]:
        return [asdict(p) for p in await geocoder.search(q)]

    @app.websocket("/ws")
    async def ws(websocket: WebSocket) -> None:
        if websocket.headers.get("origin") not in origins:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        await websocket.accept()
        queue = manager.subscribe()
        receiver = asyncio.create_task(_drain(websocket))
        try:
            await websocket.send_json(manager.status().to_json())
            while not receiver.done():
                getter = asyncio.create_task(queue.get())
                done, _ = await asyncio.wait({getter, receiver}, return_when=asyncio.FIRST_COMPLETED)
                if getter not in done:
                    getter.cancel()
                    break
                await websocket.send_json(getter.result().to_json())
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            manager.unsubscribe(queue)
            receiver.cancel()
            with suppress(asyncio.CancelledError, Exception):
                await receiver

    app.mount("/", StaticFiles(directory=static_dir, html=True), name="static")
    return app


async def _drain(websocket: WebSocket) -> None:
    """Lê (e ignora) o que o navegador mandar, só para perceber quando ele desconecta."""
    with suppress(WebSocketDisconnect):
        while True:
            await websocket.receive_text()
