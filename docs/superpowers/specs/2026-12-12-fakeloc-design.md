# Fake Loc — interface web para simular a localização do iPhone

**Data:** 2026-12-12
**Autor:** Samuel (samuel-mendes-monteiro)
**Status:** design aprovado. Próximo passo: plano de implementação (writing-plans).

---

## 1. Intenção e motivação

Hoje, para mudar a localização do iPhone pelo Mac com o `pymobiledevice3`, é preciso abrir três terminais, rodar comandos longos na ordem certa, copiar coordenadas do Google Maps e lidar com erros confusos (`TimeoutError`, a pergunta "Choose device", desconexões).

O **Fake Loc** é um único programa que cuida disso sozinho e mostra um **mapa no navegador**: você clica num lugar e o iPhone passa a estar lá.

O projeto tem dois objetivos ao mesmo tempo:
1. **Uso pessoal:** mudar a localização em segundos e sem erro.
2. **Aprendizado e portfólio:** entender os protocolos do iOS e publicar um projeto open source no GitHub. Quando aparecerem bugs que são do `pymobiledevice3` em si, eles viram pull requests para o projeto original.

## 2. Objetivos

- Iniciar com **um comando** (`sudo fakeloc`), que já abre `http://localhost:8000`.
- Cuidar automaticamente de: túnel (iOS 17+), montagem da imagem de desenvolvedor e escolha do aparelho.
- **Mapa interativo:** clicar no mapa ou buscar um endereço define a localização.
- **Favoritos** salvos (ex.: "Casa", "UnB"), aplicáveis com um clique.
- Botão **"Voltar à localização real"**.
- **Indicador de status** sempre visível: iPhone conectado? imagem montada? localização ativa (e onde)?
- **Reconexão automática:** se o cabo sair ou a conexão cair, o programa se recupera sozinho, sem reiniciar nada.
- Mensagens de erro **em português e acionáveis** (ex.: "Ative o Modo de Desenvolvedor em Ajustes > Privacidade e Segurança"), no lugar de tracebacks.

## 3. Fora do escopo (v1)

- App nativo de Mac, instalador, ícone na barra de menus.
- Distribuição para usuários sem conhecimento técnico (o público é: quem consegue rodar `pip install` e `sudo`).
- Simular movimento ao longo de uma rota ou "caminhar" (pode entrar numa v2).
- Conexão pelo Wi-Fi. A v1 é **só USB**.
- Suporte a iOS 16 ou anterior (o fluxo é diferente: imagem de desenvolvedor clássica, sem túnel). Se for fácil detectar a versão, mostrar uma mensagem clara de "não suportado".
- Windows/Linux. A v1 é testada no **macOS**. Não fazer nada que impeça outros sistemas, mas também não testar neles.

## 4. O que faria o projeto fracassar, mesmo funcionando

- **Mexer no iPhone errado.** Na rede do usuário existe outro iPhone, que já confiou no Mac e aparece pelo Wi-Fi. O Fake Loc **nunca** pode agir num aparelho que não esteja conectado por USB, e precisa mostrar com clareza qual aparelho está usando (nome e modelo).
- **Expor o servidor na rede.** O processo roda como root e controla o iPhone. O servidor deve escutar **apenas em `127.0.0.1`**, nunca em `0.0.0.0`.
- **Ser mais lento ou instável que os comandos manuais.** Se clicar no mapa demorar mais do que rodar o comando, o projeto perde o sentido.
- **Esconder falhas.** Se a localização não foi aplicada, a interface não pode mostrar "ativa".

## 5. Restrições

- **Linguagem do backend:** Python (o mesmo do `pymobiledevice3`; Python 3.14 já instalado no Mac do usuário).
- **Dependência principal:** `pymobiledevice3` usado **como biblioteca** (importado), **sem fork**. Versão de referência: **11.75.0**. A API interna é **assíncrona** (asyncio), como mostram os tracebacks.
- **Licença:** o `pymobiledevice3` é GPL-3.0, então o Fake Loc também será **GPL-3.0**.
- **Privilégios:** criar o túnel (interface `utun`) exige root, por isso o programa roda com `sudo`.
- **Aparelho de teste:** iPhone 14 Pro (`iPhone15,2`) no iOS 27.2.1, com Modo de Desenvolvedor já ativado. UDID passado por `--udid` (não versionado).

## 6. Abordagens consideradas

| Abordagem | Prós | Contras |
|---|---|---|
| **A. Página web local + backend Python** ✅ | Mapa fácil (Leaflet), usa Python + TypeScript (que o usuário já usa), multiplataforma | Ainda precisa iniciar com `sudo` |
| B. App de barra de menus (SwiftUI) | Experiência mais "nativa" | Exige aprender Swift e fazer Swift ↔ Python; dobro do trabalho; só Mac |
| C. Interface no terminal (TUI) | Mais rápida de fazer | Sem mapa, então continua sendo preciso copiar coordenadas; resolve só metade do problema |

**Escolhida: A.** O mapa é o que mais facilita o uso, a parte de estabilidade (que é a mesma nas três) fica no Python, e o projeto reaproveita o que o usuário já sabe.

## 7. Arquitetura (decidida)

```
┌──────────── Navegador (localhost:8000) ────────────┐
│  Mapa Leaflet + OSM · busca · favoritos · status   │
└───────────────▲───────────────────┬────────────────┘
                │ WebSocket (status) │ HTTP (comandos)
┌───────────────┴───────────────────▼────────────────┐
│  Backend FastAPI (um processo, root, 127.0.0.1)    │
│  ┌──────────────────────────────────────────────┐  │
│  │ DeviceManager (máquina de estados, asyncio)  │  │
│  │  · detecta iPhone via usbmux (só USB)        │  │
│  │  · cria e mantém o túnel                     │  │
│  │  · monta a imagem de desenvolvedor           │  │
│  │  · mantém o canal DVT / LocationSimulation   │  │
│  │  · reconecta e reaplica a localização        │  │
│  └──────────────────────────────────────────────┘  │
└───────────────────────┬────────────────────────────┘
                        │ pymobiledevice3 (biblioteca)
                     iPhone (USB)
```

### 7.1 Backend

- **FastAPI + uvicorn**, num único processo. O uvicorn já vem como dependência do `pymobiledevice3`.
- **Um túnel por aparelho, criado e mantido pelo próprio fakeloc.** Não usa o `tunneld` como processo separado, porque o `tunneld` também monitora o Wi-Fi (`monitor_mobdev2_task`), e é daí que vêm o `TimeoutError` e o outro iPhone na lista.
- **Conexões persistentes:** túnel, RSD e canal DVT ficam abertos e são **reutilizados** a cada mudança de localização. É isso que elimina a "demora" de hoje, em que cada comando reconecta tudo do zero.

### 7.2 DeviceManager: máquina de estados

```
SEM_APARELHO → CONECTANDO_TUNEL → MONTANDO_IMAGEM → PRONTO ⇄ LOCALIZACAO_ATIVA
      ▲                                                   │
      └──────────── (cabo removido / conexão caiu) ───────┘
                        ERRO(motivo, como resolver)
```

- Cada transição é transmitida para a interface pelo WebSocket.
- **Reconexão:** se uma chamada falhar ou o aparelho sumir, voltar a `SEM_APARELHO` e tentar de novo com backoff (1 s, 2 s, 5 s, máximo 10 s). Quando reconectar, **reaplicar a última localização** se ela ainda estiver marcada como ativa.
- **Escolha do aparelho:** só aparelhos USB. Com um só, usar ele. Com mais de um, a interface pede para escolher. O UDID pode ser fixado na configuração.
- Erros conhecidos viram mensagens em português com instrução (ver seção 9).

### 7.3 API HTTP (proposta; nomes podem mudar)

| Método | Rota | Ação |
|---|---|---|
| GET | `/api/status` | estado atual, aparelho (nome, modelo, iOS), localização ativa |
| POST | `/api/location` | `{lat, lon}`: define a localização |
| DELETE | `/api/location` | volta à localização real (`clear`) |
| GET/POST/DELETE | `/api/favorites` | lista, cria e remove favoritos |
| GET | `/api/search?q=` | geocodificação (proxy para o Nominatim) |
| WS | `/ws` | eventos de status em tempo real |

### 7.4 Frontend

- **TypeScript + Vite + Leaflet**, com tiles do OpenStreetMap.
- O build gera arquivos estáticos que o FastAPI serve. Em uso normal, não há servidor de frontend separado.
- Elementos da tela:
  - mapa ocupando a maior parte da tela; clicar coloca um marcador e mostra o botão **"Ir para cá"** (para não teletransportar por engano);
  - barra de busca de endereço;
  - lista de favoritos (aplicar, renomear, remover; botão "Salvar este lugar");
  - botão **"Voltar à localização real"**;
  - barra de status com cor (verde = ativa, amarelo = conectando, vermelho = erro + instrução) e o nome do aparelho em uso.

### 7.5 Dados

- Favoritos e configuração (UDID fixo, porta) em `~/.fakeloc/config.json`. Atenção: rodando com `sudo`, usar a home do usuário real (`SUDO_USER`), não a do root.

### 7.6 Busca de endereços

- **Nominatim (OpenStreetMap)**, chamado pelo backend. Respeitar a política de uso: no máximo 1 requisição por segundo, `User-Agent` identificando o Fake Loc, e debounce na digitação.

## 8. Comportamentos observados que o design leva em conta

Testado manualmente em 2026-12-12 com a versão 11.75.0:

1. `remote tunneld` cria o túnel por USB com sucesso (`Created tunnel --rsd ...`) e, em seguida, dá `TimeoutError` em `monitor_mobdev2_task` (a busca por Wi-Fi). É inofensivo, mas confunde.
2. `mounter auto-mount --tunnel ''` listou **dois** aparelhos: o iPhone por USB e **outro iPhone pela rede Wi-Fi** (`iPhone17,1`, `mobdev2-<udid>-<ip-da-rede-local>`).
3. `developer dvt simulate-location set` fica bloqueado ("Press Ctrl+C...") enquanto mantém a conexão.
4. **A localização simulada continuou ativa depois de tirar o cabo** e só volta ao normal quando o iPhone reinicia ou com `clear`.
5. A imagem de desenvolvedor precisa ser montada de novo a cada boot do iPhone.

Consequência do item 4: depois de aplicar, a localização vale mesmo se o Fake Loc fechar. A interface deve deixar isso claro ("A localização continua ativa até você voltar à real ou reiniciar o iPhone"), e o Fake Loc, ao iniciar, não deve supor que o iPhone está na localização real.

## 9. Erros conhecidos e mensagens

| Situação | Mensagem na interface |
|---|---|
| Modo de Desenvolvedor desligado | "Ative o Modo de Desenvolvedor: Ajustes > Privacidade e Segurança > Modo de Desenvolvedor." Oferecer um botão que chama `reveal-developer-mode`. |
| Aparelho não confia no Mac | "Desbloqueie o iPhone e toque em Confiar." |
| iPhone bloqueado durante a montagem | "Desbloqueie o iPhone para continuar." |
| Sem root | O programa nem inicia: "Rode com sudo: sudo fakeloc". |
| Nenhum aparelho USB | "Conecte o iPhone pelo cabo." |
| iOS < 17 | "Esta versão do iOS ainda não é suportada." |

## 10. Deixado para quem for implementar

- **Confirmar a API exata do `pymobiledevice3` 11.75.0** lendo o código instalado. Pontos de partida prováveis: `pymobiledevice3/remote/tunnel_service.py` (`CoreDeviceTunnelProxy`, `start_tunnel`), `pymobiledevice3/remote/remote_service_discovery.py`, `pymobiledevice3/services/mobile_image_mounter.py` (auto-mount), `pymobiledevice3/services/dvt/` (`DvtSecureSocketProxyService`, `LocationSimulation`) e `pymobiledevice3/cli/` (para ver como os comandos usados hoje montam tudo isso).
- Como detectar a conexão e desconexão do cabo (eventos do usbmux ou polling).
- Estrutura de pastas, ferramentas de teste e lint. Sugestão: `pytest` + `pytest-asyncio`, com o DeviceManager testável usando um "aparelho falso".
- Nome definitivo do projeto (`fakeloc` é provisório).
- Registrar num `UPSTREAM.md` todo bug encontrado que seja do `pymobiledevice3`, para virar issue ou PR depois.

## 11. Ordem sugerida de entrega

1. **Spike de backend:** script que, com uma conexão só, define → troca → limpa a localização várias vezes seguidas, medindo o tempo. Isso valida o ganho de velocidade e a API.
2. DeviceManager com a máquina de estados e a reconexão (testado com o aparelho falso e depois com o iPhone real tirando e pondo o cabo).
3. API HTTP + WebSocket.
4. Frontend: mapa + clicar + "Ir para cá" + status.
5. Busca, favoritos e polimento das mensagens de erro.
6. README (instalação, uso, avisos), licença GPL-3.0 e publicação no GitHub.
