"""Teste manual da Task 5: DeviceManager + Pmd3Backend com o iPhone de verdade.

    sudo .venv/bin/python spike/try_manager.py

Imprime cada mudança de estado. Ao chegar em PRONTO, aplica Brasília. Tire e recoloque o cabo
para ver a reconexão. Ctrl+C para sair (a localização continua no iPhone).
"""

import asyncio
import logging

from fakeloc.manager import DeviceManager
from fakeloc.models import Location, State
from fakeloc.pmd3_backend import Pmd3Backend

BRASILIA = Location(-15.7939, -47.8828)


async def main() -> None:
    backend = Pmd3Backend()
    mgr = DeviceManager(backend)
    q = mgr.subscribe()
    await mgr.start()
    applied = False
    try:
        while True:
            st = await q.get()
            err = f" | {st.error.code}: {st.error.message}" if st.error else ""
            dev = f" | {st.device.name} ({st.device.model}, iOS {st.device.ios_version})" if st.device else ""
            loc = f" | {st.location.lat}, {st.location.lon}" if st.location else ""
            tunnels = backend._core.get_tunnels_ips() if backend._core else {}
            print(f"{asyncio.get_running_loop().time():10.1f}  {st.state.value}{dev}{loc}{err} | túneis: {tunnels}", flush=True)
            if st.state == State.PRONTO and not applied:
                await mgr.set_location(BRASILIA)
                applied = True
    finally:
        await mgr.stop()


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("saindo")
