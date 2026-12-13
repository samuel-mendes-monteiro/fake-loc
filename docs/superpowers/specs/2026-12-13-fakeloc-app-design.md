# Fake Loc.app — app Electron para o Mac do autor

**Data:** 2026-12-13
**Status:** aprovado ("Só pro meu Mac, pode seguir").

## Intenção

Abrir o Fake Loc com um clique (Launchpad/Dock), sem Terminal e sem navegador. Uso pessoal, só neste Mac.

## Objetivos

- Clicar em "fakeloc" → janela do macOS pede a senha de administrador → o mapa abre numa janela própria.
- Fechar a janela com localização simulada ativa → perguntar se volta à localização real antes de sair.
- Ao sair, o processo Python (root) também termina, mesmo se o app travar ou for fechado à força.
- Porta livre escolhida sozinha (a 8000 é usada pelo InvestTrack).
- Passo a passo no README, com uma imagem da interface.

## Fora do escopo

- Distribuir para outras pessoas: sem Python embutido, sem assinatura ou notarização da Apple.
- Serviço root permanente (privileged helper) para não pedir senha.

## Abordagens

| Abordagem | Trade-off |
|---|---|
| **A. Electron chama o Python do `.venv` do repositório com senha via `osascript ... with administrator privileges`** ✅ | Simples; pede senha a cada abertura; depende da pasta do repositório |
| B. Python + pymobiledevice3 embutidos (PyInstaller) | App autônomo de 150+ MB; só faz sentido para distribuir |
| C. Helper root instalado via launchd | Sem senha a cada vez, mas um serviço root sempre rodando e instalação complexa |

Escolhida: A, porque o app é só para este Mac.

## Decisões

- Código em `desktop/` (JavaScript puro, sem etapa de compilação); `npm run app` gera `fakeloc.app` com
  `@electron/packager` e copia para `~/Applications`.
- **Mudança após o teste real:** o app não roda o `.venv` do repositório. O macOS (TCC) bloqueia o processo root
  iniciado pela janela de senha de ler `~/Documents`, mesmo com o app liberado nos Ajustes. Por isso o
  `npm run app` gera o wheel e o instala em `~/Library/Application Support/fakeloc/runtime`.
- O backend ganha `--parent-pid PID`: termina sozinho quando o processo do app some. O app não consegue matar um
  processo root, e assim um app fechado à força também não deixa o Python rodando. No teste real, o encerramento
  por sinal não terminava (nem com SIGTERM), então o servidor pede para o uvicorn parar e força a saída em 10 s.
- Como `osascript` não define `SUDO_USER`, o app passa `SUDO_USER=<usuário>` para a config continuar na home do
  usuário (`~/.fakeloc`).
- Log do backend em `~/Library/Logs/fakeloc.log`.
- Voltar à localização real ao sair: `fetch` feito de dentro da própria página, para passar na checagem de origem.
- Imagem do README gerada com um iPhone falso (`scripts/demo_server.py`), sem nome de aparelho, favoritos ou
  localização reais.
- Ícone próprio (adicionado depois): `desktop/icon/icon.svg`, convertido em `.icns` por `scripts/make-icon.js`.
