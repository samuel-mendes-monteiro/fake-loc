// App do Mac do Fake Loc: pede a senha de administrador, sobe o servidor Python do repositório
// como root e mostra a interface numa janela própria. Ver docs/superpowers/specs/2026-12-13-fakeloc-app-design.md.
const { app, BrowserWindow, dialog, shell } = require("electron");
const { execFile } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { appleScriptString, backendCommand, backendError, freePort, waitForServer } = require("./lib");

const LOG_PATH = path.join(os.homedir(), "Library", "Logs", "fakeloc.log");
// Cópia própria do Fake Loc, instalada pelo `npm run app` fora das pastas protegidas do macOS (ver build-app.js).
const RUNTIME = path.join(os.homedir(), "Library", "Application Support", "fakeloc", "runtime");
const FAKELOC = path.join(RUNTIME, "bin", "fakeloc");
const REBUILD_DETAIL = "Gere o app de novo: (cd desktop && npm run app), no repositório do Fake Loc.";
const PROMPT = "O Fake Loc precisa da sua senha para se conectar ao iPhone pelo cabo.";

function readLog() {
  try {
    return fs.readFileSync(LOG_PATH, "utf8");
  } catch {
    return "";
  }
}

function startBackend(port) {
  const cmd = backendCommand({ fakeloc: FAKELOC, port, parentPid: process.pid, user: os.userInfo().username, logPath: LOG_PATH });
  const script = `do shell script ${appleScriptString(cmd)} with prompt ${appleScriptString(PROMPT)} with administrator privileges`;
  return new Promise((resolve, reject) => {
    execFile("/usr/bin/osascript", ["-e", script], (err, _stdout, stderr) => {
      if (!err) return resolve();
      if (/-128/.test(stderr)) return reject(new Error("CANCELADO"));
      reject(new Error(stderr.trim() || err.message));
    });
  });
}

function logTail() {
  return readLog().trim().split("\n").slice(-8).join("\n");
}

async function fail(message, detail) {
  await dialog.showMessageBox({ type: "error", message, detail, buttons: ["Sair"] });
  app.quit();
}

let quitting = false;

async function confirmClose(win) {
  let state = null;
  try {
    state = await win.webContents.executeJavaScript("fetch('/api/status').then(r => r.json()).then(s => s.state)");
  } catch {
    // página ainda não carregou ou servidor já caiu: só sair
  }
  if (state === "localizacao_ativa") {
    const { response } = await dialog.showMessageBox(win, {
      type: "question",
      message: "A localização simulada continua ativa no iPhone.",
      detail: "Ela só volta ao normal com \"Voltar à localização real\" ou reiniciando o iPhone.",
      buttons: ["Voltar à real e sair", "Sair mantendo a simulada", "Cancelar"],
      defaultId: 0,
      cancelId: 2,
    });
    if (response === 2) return;
    if (response === 0) {
      // feito de dentro da página, para passar na checagem de origem do servidor
      await win.webContents
        .executeJavaScript("fetch('/api/location', { method: 'DELETE' }).then(r => r.ok)")
        .catch(() => false);
    }
  }
  quitting = true;
  app.quit(); // o servidor percebe pelo --parent-pid e termina sozinho
}

async function main() {
  const win = new BrowserWindow({
    width: 1280,
    height: 820,
    minWidth: 760,
    minHeight: 500,
    title: "Fake Loc",
    webPreferences: { contextIsolation: true, nodeIntegration: false, sandbox: true },
  });
  win.webContents.setWindowOpenHandler(({ url }) => {
    shell.openExternal(url); // links (ex.: atribuição do OpenStreetMap) vão para o navegador
    return { action: "deny" };
  });
  win.on("close", (e) => {
    if (quitting) return;
    e.preventDefault();
    confirmClose(win);
  });
  await win.loadFile(path.join(__dirname, "loading.html"));

  const port = await freePort();
  const origin = `http://127.0.0.1:${port}`;
  win.webContents.on("will-navigate", (e, url) => {
    if (!url.startsWith(origin)) {
      e.preventDefault();
      shell.openExternal(url);
    }
  });

  if (!fs.existsSync(FAKELOC)) {
    quitting = true;
    return fail("Não achei a cópia do Fake Loc usada pelo app.", `Falta ${FAKELOC}.\n\n${REBUILD_DETAIL}`);
  }

  fs.rmSync(LOG_PATH, { force: true }); // log antigo não pode ser confundido com o desta subida
  try {
    await startBackend(port);
  } catch (err) {
    quitting = true;
    if (err.message === "CANCELADO") return app.quit();
    return fail("Não foi possível iniciar o Fake Loc.", err.message);
  }
  const up = await waitForServer(`${origin}/api/status`, { isDead: () => backendError(readLog()) !== null });
  if (!up) {
    quitting = true;
    if (backendError(readLog()) === "SEM_ACESSO") {
      return fail("O macOS bloqueou o acesso a um arquivo do Fake Loc.", `${logTail()}\n\n${REBUILD_DETAIL}`);
    }
    return fail("O servidor do Fake Loc não respondeu.", `${logTail()}\n\nLog completo: ${LOG_PATH}`);
  }
  await win.loadURL(`${origin}/`);
}

if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on("second-instance", () => {
    const [win] = BrowserWindow.getAllWindows();
    if (win) {
      if (win.isMinimized()) win.restore();
      win.focus();
    }
  });
  app.whenReady().then(main);
  app.on("window-all-closed", () => app.quit());
}
