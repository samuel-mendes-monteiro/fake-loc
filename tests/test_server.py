import time

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from fakeloc.config import ConfigStore
from fakeloc.geocode import Place
from fakeloc.manager import DeviceManager
from fakeloc.models import DeviceInfo, FakeLocError
from fakeloc.server import create_app
from fakes import FakeBackend

IPHONE = DeviceInfo("00008120-AAAA", "iPhone de Teste", "iPhone 14 Pro", "27.2.1")
ORIGIN = {"Origin": "http://localhost:8000"}
WS_URL = "ws://127.0.0.1:8000/ws"  # o TestClient usa "testserver" como host se a URL for relativa


class FakeGeocoder:
    def __init__(self, places=None, error=None) -> None:
        self.places = places or []
        self.error = error

    async def search(self, q: str, limit: int = 5):
        if self.error:
            raise self.error
        return self.places


@pytest.fixture
def setup(tmp_path):
    def _setup(devices=(IPHONE,), geocoder=None):
        backend = FakeBackend(list(devices))
        mgr = DeviceManager(backend, poll_interval=0.01)
        store = ConfigStore(tmp_path / "c.json", owner=None)
        app = create_app(mgr, store, geocoder or FakeGeocoder(), port=8000, static_dir=tmp_path)
        client = TestClient(app, base_url="http://127.0.0.1:8000", headers=ORIGIN)
        return client, backend

    return _setup


def wait_state(client: TestClient, state: str, timeout: float = 2.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        body = client.get("/api/status").json()
        if body["state"] == state:
            return body
        time.sleep(0.01)
    raise AssertionError(f"esperava {state}, está {body['state']}")


def test_status_shape(setup):
    client, _ = setup()
    with client:
        body = client.get("/api/status").json()
    assert set(body) == {"state", "device", "location", "error", "candidates", "last_applied"}


def test_set_location_ok(setup):
    client, _ = setup()
    with client:
        wait_state(client, "pronto")
        r = client.post("/api/location", json={"lat": -15.7939, "lon": -47.8828})
    assert r.status_code == 200
    assert r.json()["state"] == "localizacao_ativa"
    assert r.json()["location"] == {"lat": -15.7939, "lon": -47.8828}


@pytest.mark.parametrize(
    "body",
    ['{"lat": 91, "lon": 0}', '{"lat": 0, "lon": -181}', '{"lat": "x", "lon": 0}', '{"lat": NaN, "lon": 0}',
     '{"lat": Infinity, "lon": 0}', "{}", "nada"],
)
def test_invalid_coordinates_422(setup, body):
    client, backend = setup()
    with client:
        wait_state(client, "pronto")
        r = client.post("/api/location", content=body, headers={"Content-Type": "application/json"})
    assert r.status_code == 422
    assert r.json()["code"] == "INVALID_INPUT"
    assert backend.sessions[0].calls == []


def test_set_without_device_409(setup):
    client, _ = setup(devices=())
    with client:
        r = client.post("/api/location", json={"lat": 0, "lon": 0})
    assert r.status_code == 409
    assert r.json() == {"code": "NOT_READY", "message": "Aguarde: conectando ao iPhone.", "action": None}


def test_clear_location(setup):
    client, _ = setup()
    with client:
        wait_state(client, "pronto")
        client.post("/api/location", json={"lat": 1, "lon": 2})
        r = client.delete("/api/location")
    assert r.status_code == 200 and r.json()["state"] == "pronto"


def test_foreign_origin_rejected(setup):
    client, backend = setup()
    with client:
        wait_state(client, "pronto")
        r = client.post("/api/location", json={"lat": 1, "lon": 2}, headers={"Origin": "http://evil.example"})
    assert r.status_code == 403
    assert r.json()["code"] == "FORBIDDEN_ORIGIN"
    assert backend.sessions[0].calls == []


def test_missing_origin_rejected_on_post(setup):
    client, _ = setup()
    client.headers.pop("Origin")
    with client:
        r = client.post("/api/favorites", json={"name": "Casa", "lat": 1, "lon": 2})
    assert r.status_code == 403


def test_get_without_origin_allowed(setup):
    client, _ = setup()
    client.headers.pop("Origin")
    with client:
        assert client.get("/api/status").status_code == 200


def test_bad_host_rejected(setup):
    client, _ = setup()
    with client:
        r = client.get("/api/status", headers={"Host": "evil.example"})
    assert r.status_code == 400


def test_ws_sends_status_and_updates(setup):
    client, _ = setup()
    with client:
        wait_state(client, "pronto")
        with client.websocket_connect(WS_URL, headers=ORIGIN) as ws:
            assert ws.receive_json()["state"] == "pronto"
            client.post("/api/location", json={"lat": 1, "lon": 2})
            assert ws.receive_json()["state"] == "localizacao_ativa"


def test_ws_foreign_origin_closed(setup):
    client, _ = setup()
    with (
        client,
        pytest.raises(WebSocketDisconnect) as info,
        client.websocket_connect(WS_URL, headers={"Origin": "http://evil.example"}) as ws,
    ):
        ws.receive_json()
    assert info.value.code == 1008


def test_choose_device(setup):
    other = DeviceInfo("00008120-BBBB", "Outro", "iPhone 15", "27.0")
    client, _ = setup(devices=(IPHONE, other))
    with client:
        wait_state(client, "escolhendo_aparelho")
        assert client.post("/api/device", json={"udid": "nao-existe"}).status_code == 404
        assert client.post("/api/device", json={"udid": other.udid}).status_code == 200
        assert wait_state(client, "pronto")["device"]["udid"] == other.udid


def test_reveal_developer_mode(setup):
    client, backend = setup()
    with client:
        wait_state(client, "pronto")
        assert client.post("/api/device/reveal-developer-mode").status_code == 204
    assert backend.revealed == [IPHONE.udid]


def test_favorites_crud(setup):
    client, _ = setup()
    with client:
        r = client.post("/api/favorites", json={"name": "Casa", "lat": -15.79, "lon": -47.88})
        assert r.status_code == 201
        fav_id = r.json()["id"]
        assert [f["name"] for f in client.get("/api/favorites").json()] == ["Casa"]
        assert client.patch(f"/api/favorites/{fav_id}", json={"name": "Minha casa"}).json()["name"] == "Minha casa"
        assert client.delete(f"/api/favorites/{fav_id}").status_code == 204
        assert client.get("/api/favorites").json() == []
        assert client.delete(f"/api/favorites/{fav_id}").status_code == 404
        assert client.patch("/api/favorites/xyz", json={"name": "a"}).status_code == 404


@pytest.mark.parametrize("name", ["", "   ", "x" * 61])
def test_favorite_bad_name_422(setup, name):
    client, _ = setup()
    with client:
        assert client.post("/api/favorites", json={"name": name, "lat": 1, "lon": 2}).status_code == 422


def test_search_proxies_geocoder(setup):
    client, _ = setup(geocoder=FakeGeocoder([Place("UnB", -15.76, -47.87)]))
    with client:
        r = client.get("/api/search", params={"q": "unb"})
    assert r.json() == [{"name": "UnB", "lat": -15.76, "lon": -47.87}]


def test_search_failure_502(setup):
    err = FakeLocError("SEARCH_FAILED", "A busca de endereços falhou. Tente de novo em instantes.")
    client, _ = setup(geocoder=FakeGeocoder(error=err))
    with client:
        r = client.get("/api/search", params={"q": "unb"})
    assert r.status_code == 502 and r.json()["code"] == "SEARCH_FAILED"
