# locsim

Simula a localização do iPhone pelo Mac: um mapa no navegador onde um clique muda o GPS do aparelho.

## O problema

Dá para mudar a localização do iPhone pelo Mac com o [pymobiledevice3](https://github.com/doronz88/pymobiledevice3),
mas o caminho é trabalhoso:

- abrir **três terminais** e rodar comandos longos, na ordem certa, com `sudo`;
- copiar coordenadas do Google Maps e colar no comando;
- lidar com erros confusos (`TimeoutError`, a pergunta "Choose device", túnel que cai quando o cabo sai);
- cuidar para não mexer no aparelho errado (outro iPhone na mesma rede também aparece na lista).

## A ideia

Um **único comando** que faz tudo isso sozinho e mostra um **mapa**: você clica num lugar e o iPhone passa a
estar lá. Sem copiar coordenadas, sem terminais extras e com mensagens de erro em português que dizem o que fazer.

O locsim não reinventa a comunicação com o iPhone: ele usa o `pymobiledevice3` como biblioteca e cuida da parte
que faltava, a experiência de uso.

## O que eu fiz

- **Interface web** (TypeScript + Vite + Leaflet): mapa do OpenStreetMap, busca de endereços, favoritos, botão
  "Voltar à localização real" e modo escuro.
- **Barra de status** sempre visível: verde só quando o iPhone confirmou a localização, amarelo enquanto conecta,
  vermelho quando você precisa agir.
- **Backend em Python** (FastAPI): cria o túnel com o iPhone (iOS 17+), monta a imagem de desenvolvedor e envia
  a localização, tudo pelo `pymobiledevice3`.
- **Reconexão automática:** se o cabo sair e voltar, o locsim recria a conexão e reaplica o último ponto.
- **Só cabo USB:** nunca age em aparelhos conectados pelo Wi-Fi, o que evita mexer no iPhone errado.
- **Seguro por padrão:** roda como root (exigência do túnel), por isso escuta só em `127.0.0.1` e recusa pedidos
  vindos de outros sites.
- **Contornos para dois bugs do pymobiledevice3** achados testando com um iPhone real (o monitor USB morria ao
  tirar o cabo, e a reconexão travava no túnel antigo). Detalhes em [docs/pymobiledevice3.md](docs/pymobiledevice3.md).
- **Testes:** 90 no backend (com um iPhone falso) e 15 no frontend.

## Requisitos

- macOS (é onde foi testado; não há nada que impeça Linux, mas não foi testado).
- Python 3.14.
- iPhone com **iOS 17 ou mais novo**, com o **Modo de Desenvolvedor** ativado
  (Ajustes > Privacidade e Segurança > Modo de Desenvolvedor).
- **Cabo USB.** O locsim não usa Wi-Fi em nenhum momento.
- Para compilar o frontend a partir do código: Node.js 20+.

## Instalação

```bash
git clone https://github.com/samuel-mendes-monteiro/locsim.git
cd locsim
python3.14 -m venv .venv
.venv/bin/pip install -e '.[dev]'
(cd web && npm install && npm run build)
```

## Uso

```bash
sudo .venv/bin/locsim
```

O navegador abre sozinho. Clique no mapa e depois em **"Ir para cá"**; a barra fica verde quando o iPhone
confirmar. Busque endereços, salve favoritos e use **"Voltar à localização real"** para desfazer.

| Opção | O que faz |
|---|---|
| `--port 8765` | usa outra porta (a padrão é 8000) |
| `--udid <UDID>` | usa só este iPhone, se houver mais de um no cabo |
| `--no-browser` | não abre o navegador |

Favoritos e configuração ficam em `~/.locsim/config.json` (na sua home, mesmo rodando com `sudo`).

## Avisos

- **Roda como root**, porque criar o túnel com o iPhone exige. Por isso o servidor escuta **só em
  `127.0.0.1`** e recusa comandos que não venham da própria página do locsim (proteção contra outros sites
  abertos no navegador).
- **A localização simulada continua ativa depois de fechar o locsim.** Ela só volta ao normal com
  "Voltar à localização real" ou reiniciando o iPhone.
- A imagem de desenvolvedor é montada de novo a cada vez que o iPhone reinicia; o locsim faz isso sozinho.

## Mensagens de erro

| Na tela | O que fazer |
|---|---|
| Conecte o iPhone pelo cabo. | Conecte o cabo USB. |
| Desbloqueie o iPhone e toque em Confiar. | Desbloqueie e confirme "Confiar neste computador". |
| Desbloqueie o iPhone para continuar. | Desbloqueie o iPhone. |
| Ative o Modo de Desenvolvedor: Ajustes > Privacidade e Segurança > Modo de Desenvolvedor. | Use o botão "Mostrar opção no iPhone" e ative a opção (o iPhone reinicia). |
| Esta versão do iOS ainda não é suportada. | O locsim precisa de iOS 17 ou mais novo. |
| A conexão com o iPhone caiu. Reconectando… | Espere; o locsim reconecta sozinho. |
| Rode com sudo: sudo locsim | Rode o comando com `sudo`. |

## Desenvolvimento

```bash
.venv/bin/pytest            # backend (usa um iPhone falso)
(cd web && npm test)        # frontend
LOCSIM_DEV=1 sudo -E .venv/bin/locsim --no-browser   # backend aceitando o Vite
(cd web && npm run dev)     # frontend com recarga automática em localhost:5173
```

O design está em [docs/superpowers/specs](docs/superpowers/specs/2026-12-12-locsim-design.md), o plano em
[docs/superpowers/plans](docs/superpowers/plans/2026-12-12-locsim.md) e as medições com o iPhone real em
[docs/spike.md](docs/spike.md).

## Créditos

O locsim é construído sobre o [pymobiledevice3](https://github.com/doronz88/pymobiledevice3), de doronz88 e
contribuidores (GPL-3.0): túnel, montagem da imagem e simulação de localização vêm dele. O que é usado, o que
foi adaptado e os contornos para comportamentos da biblioteca estão em
[docs/pymobiledevice3.md](docs/pymobiledevice3.md).

Mapa: [Leaflet](https://leafletjs.com) com tiles e busca do [OpenStreetMap](https://www.openstreetmap.org)
(Nominatim).

## Licença

GPL-3.0. Veja [LICENSE](LICENSE).
