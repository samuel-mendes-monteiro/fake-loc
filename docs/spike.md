# Spike da Task 1 — resultados

**Data:** 2026-12-12 · **pymobiledevice3:** 11.75.0 · **Aparelho:** iPhone 14 Pro (`iPhone15,2`), iOS 27.2.1, no cabo USB · **Mac:** macOS (Darwin 25.5)

Script: [`spike/spike_location.py`](../spike/spike_location.py).

## Modo escolhido: `ncm`

`TunneldCore(protocol=TCP, wifi_monitor=False, mobdev2_monitor=False, usb_monitor=True, usbmux_monitor=False)`.

- O túnel sobe pelo monitor `ncm` (interface USB-NCM) no iOS 27.2.1.
- `get_tunnels_ips()` só listou o UDID do cabo.
- O modo `usbmux` **não foi rodado**: o `usbmuxd` deste Mac lista outro iPhone como `Network`, e o monitor `usbmux` criaria túnel para ele. A v1 é só cabo, então `tunnel_core.py` (Task 5, Step 1) não é necessário.

## Tempos (uma conexão, reaproveitada)

| Fase | Tempo |
|---|---|
| Túnel (até `get_tunnel` responder) | ~400 ms |
| RSD | 45–63 ms |
| `auto_mount` (já montada) | 27–71 ms |
| `DvtProvider` + `LocationSimulation` | 36–68 ms |
| `set` | mediana 3 ms, máx 7 ms (22 chamadas) |
| `clear` | < 1 ms (não espera resposta) |
| `set` logo após `clear` | 5–11 ms, funciona |

Do zero até a primeira localização aplicada: ~0,6 s. Cada troca depois disso: ~3 ms.

## Tirar e recolocar o cabo (`--watch`)

1. Com o cabo fora, o `set` **não falha logo**: fica bloqueado. Sem limite, levou ~10 s e terminou com `pymobiledevice3.exceptions.ConnectionTerminatedError: The DTX service channel closed before replying (connection closing).` (o log também mostra `DTX reader exiting with error: [Errno 65] No route to host`). Com `asyncio.wait_for(..., 3)`, vira `TimeoutError` em 3 s.
2. Fechar DVT/RSD depois disso é imediato.
3. **O túnel antigo continua em `core.get_tunnel(udid)` por vários segundos depois de o cabo sair** (6,6 s neste teste). Logo depois aparece o túnel novo, com **outro endereço**. Ou seja: "tem túnel?" não basta para saber se a sessão está viva; é preciso comparar o endereço.
4. Do erro até o túnel novo: 7,8 s (inclui o tempo com o cabo fora). Reabrir RSD + mount + DVT: ~110 ms. As trocas voltaram a funcionar sozinhas.
5. Entre o primeiro teste (sem limite) e o segundo, um processo ficou travado ao fechar a sessão e esperar o túnel sumir: motivo para pôr limite de tempo em tudo que fala com o iPhone.

## Não medido

- **iPhone bloqueado durante o `auto_mount`:** a imagem já estava montada e só desmonta quando o iPhone reinicia. Fica para o teste manual da Task 5 (reiniciar o iPhone e conectar ainda bloqueado).
- **`clear` sem confirmação:** `stop_location_simulation` é `expects_reply=False`. Um `set` logo depois funciona, então o canal sobrevive ao `clear`, mas não há confirmação de que o iPhone voltou à localização real.

## Consequências para o plano

- Task 3: `TimeoutError` (e `asyncio.TimeoutError`) entra em `DISCONNECTED`.
- Task 4: o backend expõe `tunnel_id(udid) -> str | None` (endereço do túnel) no lugar de `has_tunnel`; o manager reabre a sessão quando o id muda ou some. Toda chamada ao iPhone (`set`, `clear`, abrir, fechar) tem limite de tempo: 3 s.
- Task 5: modo `ncm`; sem `tunnel_core.py`.
