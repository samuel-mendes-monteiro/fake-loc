"""Busca de endereços no Nominatim (OpenStreetMap), respeitando a política de uso: 1 req/s e User-Agent."""

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

import httpx

from fakeloc import __version__
from fakeloc.models import FakeLocError

URL = "https://nominatim.openstreetmap.org/search"
USER_AGENT = f"fakeloc/{__version__} (+https://github.com/samuel-mendes-monteiro/fake-loc)"
SEARCH_FAILED = FakeLocError("SEARCH_FAILED", "A busca de endereços falhou. Tente de novo em instantes.")


@dataclass(frozen=True)
class Place:
    name: str
    lat: float
    lon: float


class Geocoder:
    def __init__(
        self,
        client: httpx.AsyncClient,
        *,
        min_interval: float = 1.0,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._client = client
        self._min_interval = min_interval
        self._clock = clock
        self._sleep = sleep
        self._lock = asyncio.Lock()
        self._last: float | None = None

    async def search(self, q: str, limit: int = 5) -> list[Place]:
        q = q.strip()
        if not q:
            return []
        async with self._lock:
            if self._last is not None:
                wait = self._last + self._min_interval - self._clock()
                if wait > 0:
                    await self._sleep(wait)
            self._last = self._clock()
            try:
                resp = await self._client.get(
                    URL,
                    params={"q": q, "format": "jsonv2", "limit": limit, "accept-language": "pt-BR"},
                    headers={"User-Agent": USER_AGENT},
                    timeout=10,
                )
                resp.raise_for_status()
                return [Place(r["display_name"], float(r["lat"]), float(r["lon"])) for r in resp.json()]
            except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
                raise SEARCH_FAILED from exc
