"""Spike da Task 1: mede set/troca/clear da localização com uma conexão só, sobre o TunneldCore.

Uso (precisa de root para criar o túnel):

    sudo .venv/bin/python spike/spike_location.py --udid <UDID> --mode ncm
    sudo .venv/bin/python spike/spike_location.py --udid <UDID> --mode usbmux
    sudo .venv/bin/python spike/spike_location.py --udid <UDID> --mode ncm --watch   # teste de tirar o cabo

Só cabo USB: o TunneldCore roda com wifi_monitor=False e mobdev2_monitor=False.
"""

import argparse
import asyncio
import logging
import sys
import time
import traceback
from contextlib import AsyncExitStack, suppress

from pymobiledevice3.exceptions import AlreadyMountedError
from pymobiledevice3.remote.common import TunnelProtocol
from pymobiledevice3.remote.remote_service_discovery import RemoteServiceDiscoveryService
from pymobiledevice3.services.dvt.instruments.dvt_provider import DvtProvider
from pymobiledevice3.services.dvt.instruments.location_simulation import LocationSimulation
from pymobiledevice3.services.mobile_image_mounter import auto_mount
from pymobiledevice3.tunneld.server import TunneldCore
from pymobiledevice3.usbmux import list_devices

BRASILIA = (-15.7939, -47.8828)
UNB = (-15.7631, -47.8706)


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def describe(exc: BaseException) -> str:
    return f"{type(exc).__module__}.{type(exc).__qualname__}: {exc}"


def make_core(mode: str) -> TunneldCore:
    return TunneldCore(
        protocol=TunnelProtocol.TCP,
        wifi_monitor=False,
        mobdev2_monitor=False,
        usb_monitor=(mode == "ncm"),
        usbmux_monitor=(mode == "usbmux"),
    )


async def wait_tunnel(core: TunneldCore, udid: str, timeout: float):
    start = time.perf_counter()
    while time.perf_counter() - start < timeout:
        tun = core.get_tunnel(udid)
        if tun is not None:
            return tun, time.perf_counter() - start
        await asyncio.sleep(0.2)
    return None, time.perf_counter() - start


async def open_location(stack: AsyncExitStack, address: str, port: int) -> tuple[LocationSimulation, dict[str, float]]:
    times: dict[str, float] = {}
    t = time.perf_counter()
    rsd = await stack.enter_async_context(RemoteServiceDiscoveryService((address, port)))
    times["rsd"] = time.perf_counter() - t
    log(f"RSD ok: {rsd.product_type} iOS {rsd.product_version}")

    t = time.perf_counter()
    try:
        await auto_mount(rsd)
        log("imagem de desenvolvedor montada agora")
    except AlreadyMountedError:
        log("imagem de desenvolvedor já estava montada")
    times["mount"] = time.perf_counter() - t

    t = time.perf_counter()
    dvt = await stack.enter_async_context(DvtProvider(rsd))
    location = await stack.enter_async_context(LocationSimulation(dvt))
    times["dvt"] = time.perf_counter() - t
    return location, times


async def timed(label: str, coro) -> float:
    t = time.perf_counter()
    await coro
    dt = time.perf_counter() - t
    log(f"{label}: {dt * 1000:.0f} ms")
    return dt


def median(values: list[float]) -> float:
    s = sorted(values)
    n = len(s)
    return (s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2) if s else float("nan")


async def rounds_test(location: LocationSimulation, rounds: int) -> None:
    sets: list[float] = []
    clears: list[float] = []
    for i in range(rounds):
        sets.append(await timed(f"[{i + 1}/{rounds}] set Brasília", location.set(*BRASILIA)))
        sets.append(await timed(f"[{i + 1}/{rounds}] set UnB", location.set(*UNB)))
        clears.append(await timed(f"[{i + 1}/{rounds}] clear", location.clear()))
    # set logo após clear: serve de confirmação de que o canal continua vivo?
    await timed("set logo após clear", location.set(*BRASILIA))
    await timed("clear final", location.clear())
    log(f"RESUMO set: mediana {median(sets) * 1000:.0f} ms, máx {max(sets) * 1000:.0f} ms ({len(sets)} chamadas)")
    log(f"RESUMO clear: mediana {median(clears) * 1000:.0f} ms, máx {max(clears) * 1000:.0f} ms")


async def watch_test(
    core: TunneldCore, udid: str, location: LocationSimulation, stack: AsyncExitStack, old_address: str
) -> None:
    """Alterna a localização a cada 2 s. Tire e recoloque o cabo para ver a exceção e o tempo de volta."""
    log("MODO WATCH: alternando a cada 2 s. Tire o cabo, espere, recoloque. Ctrl+C para sair.")
    points = [BRASILIA, UNB]
    i = 0
    while True:
        started = time.perf_counter()
        try:
            await asyncio.wait_for(location.set(*points[i % 2]), timeout=3)
            log(f"set {points[i % 2]} ok")
            i += 1
            await asyncio.sleep(2)
            continue
        except (asyncio.CancelledError, KeyboardInterrupt):
            raise
        except Exception as exc:  # noqa: BLE001 - o spike quer registrar qualquer exceção
            log(f"EXCEÇÃO NO SET após {time.perf_counter() - started:.1f} s: {describe(exc)}")
        lost_at = time.perf_counter()

        log("fechando DVT/RSD antigos (limite 3 s)...")
        try:
            await asyncio.wait_for(stack.aclose(), timeout=3)
            log("fechados")
        except Exception as exc:  # noqa: BLE001
            log(f"fechar travou/falhou: {describe(exc)}")

        log(f"esperando túnel novo (endereço diferente de {old_address}); recoloque o cabo se ainda não recolocou")
        last_seen = "?"
        tun = None
        while time.perf_counter() - lost_at < 600:
            current = core.get_tunnel(udid)
            seen = current.address if current else "nenhum"
            if seen != last_seen:
                log(f"túnel no TunneldCore: {seen} ({time.perf_counter() - lost_at:.1f} s)")
                last_seen = seen
            if current is not None and current.address != old_address:
                tun = current
                break
            await asyncio.sleep(0.2)
        if tun is None:
            log("túnel novo não apareceu em 10 min; saindo")
            return
        log(f"TÚNEL RECRIADO {time.perf_counter() - lost_at:.1f} s depois da exceção")
        old_address = tun.address
        stack = AsyncExitStack()
        try:
            location, times = await open_location(stack, tun.address, tun.port)
            log(f"reaberto: {', '.join(f'{k} {v * 1000:.0f} ms' for k, v in times.items())}")
        except Exception as exc2:  # noqa: BLE001
            log(f"EXCEÇÃO AO REABRIR: {describe(exc2)}")
            traceback.print_exc()
            return


async def main(udid: str, mode: str, rounds: int, timeout: float, watch: bool) -> int:
    usb = [d for d in await list_devices() if d.is_usb and d.matches_udid(udid)]
    if not usb:
        log(f"Nenhum aparelho USB com UDID {udid}. Conecte o iPhone pelo cabo.")
        return 1
    log(f"aparelho USB encontrado: {usb[0].serial}; modo {mode}")

    core = make_core(mode)
    core.start()
    stack = AsyncExitStack()
    try:
        tun, dt = await wait_tunnel(core, udid, timeout)
        if tun is None:
            log(f"TÚNEL NÃO SUBIU em {timeout:.0f} s no modo {mode}")
            return 2
        log(f"túnel: {dt * 1000:.0f} ms ({tun.interface} {tun.address} {tun.port})")

        location, times = await open_location(stack, tun.address, tun.port)
        log(f"fases: {', '.join(f'{k} {v * 1000:.0f} ms' for k, v in times.items())}")

        await rounds_test(location, rounds)
        if watch:
            await watch_test(core, udid, location, stack, tun.address)
        return 0
    except Exception as exc:  # noqa: BLE001 - o spike quer registrar qualquer exceção
        log(f"FALHOU: {describe(exc)}")
        traceback.print_exc()
        return 3
    finally:
        log(f"túneis do TunneldCore: {core.get_tunnels_ips()}")
        with suppress(Exception):
            await asyncio.wait_for(stack.aclose(), timeout=3)
        await core.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--udid", required=True)
    parser.add_argument("--mode", choices=["ncm", "usbmux"], required=True)
    parser.add_argument("--rounds", type=int, default=10)
    parser.add_argument("--timeout", type=float, default=30.0, help="segundos esperando o túnel")
    parser.add_argument("--watch", action="store_true", help="depois das rodadas, alterna até Ctrl+C (teste do cabo)")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.WARNING)
    try:
        sys.exit(asyncio.run(main(args.udid, args.mode, args.rounds, args.timeout, args.watch)))
    except KeyboardInterrupt:
        log("interrompido")
