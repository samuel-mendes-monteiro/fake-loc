// App do Mac do locsim: pede a senha de administrador, sobe o servidor Python do repositório
// como root e mostra a interface numa janela própria. Ver docs/superpowers/specs/2026-12-13-locsim-app-design.md.
const { app, BrowserWindow, dialog, shell } = require("electron");
const { execFile } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { appleScriptString, backendCommand, freePort, waitForServer } = require("./lib");

const LOG_PATH = path.join(os.homedir(), "Library", "Logs", "locsim.log");
const PROMPT = "O locsim precisa da sua senha para se conectar ao iPhone pelo cabo.";

function repoRoot() {
  if (process.env.LOCSIM_REPO) return process.env.LOCSIM_REPO;
  try {
    return JSON.parse(fs.readFileSync(path.join(__dirname, "repo.json"), "utf8")).root; // gravado no build
  } catch {
    return path.resolve(__dirname, ".."); // `npm start` de dentro do repositório
  }
}

function startBackend(port) {
  const locsim = path.join(repoRoot(), ".venv", "bin", "locsim");
  if (!fs.existsSync(locsim)) {
    return Promise.reject(new Error(`Não achei ${locsim}. Instale o locsim no repositório (veja o README).`));
  }
  const cmd = backendCommand({ locsim, port, parentPid: process.pid, user: os.userInfo().username, logPath: LOG_PATH });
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
  try {
    return fs.readFileSync(LOG_PATH, "utf8").trim().split("\n").slice(-8).join("\n");
  } catch {
    return "";
  }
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
    title: "locsim",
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

  try {
    await startBackend(port);
  } catch (err) {
    quitting = true;
    if (err.message === "CANCELADO") return app.quit();
    return fail("Não foi possível iniciar o locsim.", err.message);
  }
  if (!(await waitForServer(`${origin}/api/status`))) {
    quitting = true;
    return fail("O servidor do locsim não respondeu.", `${logTail()}\n\nLog completo: ${LOG_PATH}`);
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
