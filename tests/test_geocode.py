import httpx
import pytest

from fakeloc.geocode import USER_AGENT, Geocoder, Place
from fakeloc.models import FakeLocError


def client_with(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


class FakeClock:
    def __init__(self) -> None:
        self.now = 100.0
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


async def test_parses_results():
    def handler(request):
        return httpx.Response(200, json=[{"display_name": "UnB", "lat": "-15.76", "lon": "-47.87"}])

    async with client_with(handler) as client:
        assert await Geocoder(client).search("unb") == [Place("UnB", -15.76, -47.87)]


async def test_sends_user_agent_and_params():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json=[])

    async with client_with(handler) as client:
        await Geocoder(client).search("Universidade de Brasília")
    req = seen[0]
    assert req.headers["User-Agent"] == USER_AGENT
    assert req.url.host == "nominatim.openstreetmap.org"
    assert req.url.params["q"] == "Universidade de Brasília"
    assert req.url.params["format"] == "jsonv2"
    assert req.url.params["limit"] == "5"
    assert req.url.params["accept-language"] == "pt-BR"


async def test_user_agent_has_no_email():
    assert USER_AGENT.startswith("fakeloc/") and "@" not in USER_AGENT


async def test_rate_limit_one_per_second():
    clock = FakeClock()
    async with client_with(lambda r: httpx.Response(200, json=[])) as client:
        geo = Geocoder(client, clock=clock, sleep=clock.sleep)
        await geo.search("a b c")
        await geo.search("d e f")
    assert clock.sleeps == [pytest.approx(1.0)]


async def test_empty_query_skips_network():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, json=[])

    async with client_with(handler) as client:
        assert await Geocoder(client).search("   ") == []
    assert calls == []


async def test_http_error_becomes_fakeloc_error():
    async with client_with(lambda r: httpx.Response(503)) as client:
        with pytest.raises(FakeLocError) as info:
            await Geocoder(client).search("unb")
    assert info.value.code == "SEARCH_FAILED"
    assert info.value.message == "A busca de endereços falhou. Tente de novo em instantes."
