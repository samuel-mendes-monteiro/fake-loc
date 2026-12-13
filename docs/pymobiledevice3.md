# pymobiledevice3 no Fake Loc

O Fake Loc é construído sobre o [pymobiledevice3](https://github.com/doronz88/pymobiledevice3),
de doronz88 e contribuidores, licenciado sob a GPL-3.0. Versão de referência: **11.75.0**.

## Usado como biblioteca

| Módulo | Para quê |
|---|---|
| `pymobiledevice3.tunneld.server.TunneldCore` (só `usb_monitor`) | detectar o cabo e criar/recriar o túnel |
| `pymobiledevice3.remote.remote_service_discovery.RemoteServiceDiscoveryService` | conexão RSD sobre o túnel |
| `pymobiledevice3.services.mobile_image_mounter.auto_mount` | montar a imagem de desenvolvedor |
| `pymobiledevice3.services.dvt.instruments` (`DvtProvider`, `LocationSimulation`) | definir e limpar a localização |
| `pymobiledevice3.usbmux.list_devices` | listar aparelhos no cabo |

## Copiado/adaptado

Todo arquivo desta tabela começa com o cabeçalho de crédito definido no plano.

| Arquivo nosso | Origem | Versão | O que mudou |
|---|---|---|---|

## Bugs e contornos

| Data | Versão | Sintoma | Contorno |
|---|---|---|---|
| 2026-12-12 | 11.75.0 | Com o cabo fora, `LocationSimulation.set` fica bloqueado ~10 s antes de `ConnectionTerminatedError`. | Limite de 3 s em toda chamada ao iPhone. |
| 2026-12-12 | 11.75.0 | `TunneldCore.get_tunnel` continua devolvendo o túnel velho por segundos depois de o cabo sair; depois troca por um com outro endereço. | Comparar o endereço do túnel, não só a presença. |
| 2026-12-12 | 11.75.0 | `LocationSimulation.clear` não espera resposta (`expects_reply=False`). | Nenhum; a interface diz "pedido enviado". |
| 2026-12-12 | 11.75.0 | `TunneldCore` com `usbmux_monitor=True` cria túnel também para aparelhos `Network`. | Usar só `usb_monitor` (NCM). |
| 2026-12-12 | 11.75.0 | Ao tirar o cabo, `TunneldCore.monitor_usb_task` pode morrer com `ioregistry.exceptions.IORegistryException: Failed to create properties: 268435459` (em `OSUTILS.usb_rsd_addresses`); depois disso nenhum túnel é recriado. | `Pmd3Backend` confere `core.tasks` a cada ciclo e chama `core.start()` se o monitor morreu. |
| 2026-12-12 | 11.75.0 | Ao recolocar o cabo, abrir RSD no túnel velho (ainda listado) trava ~60–75 s com `TimeoutError(60, "Connect call failed ...")`. | O manager ignora o túnel de antes da desconexão por até 15 s, e o RSD tem limite de 5 s. |
