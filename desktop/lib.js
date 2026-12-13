// Funções sem Electron, para dar para testar com `node --test`.
const net = require("node:net");

function shellQuote(s) {
  return `'${String(s).replace(/'/g, "'\\''")}'`;
}

function appleScriptString(s) {
  return `"${String(s).replace(/\\/g, "\\\\").replace(/"/g, '\\"')}"`;
}

/**
 * Comando que o app roda como root (pela janela de senha do macOS).
 * - SUDO_USER: o osascript não define, e a config precisa ficar na home do usuário (~/.locsim).
 * - --parent-pid: o servidor termina sozinho quando o app fecha (o app não pode encerrar um processo root).
 * - `&`: o osascript volta logo; a saída vai para o log.
 */
function backendCommand({ locsim, port, parentPid, user, logPath }) {
  return (
    `SUDO_USER=${shellQuote(user)} ${shellQuote(locsim)} --port ${port} --no-browser --parent-pid ${parentPid}` +
    ` > ${shellQuote(logPath)} 2>&1 &`
  );
}

function freePort() {
  return new Promise((resolve, reject) => {
    const srv = net.createServer();
    srv.unref();
    srv.on("error", reject);
    srv.listen(0, "127.0.0.1", () => {
      const { port } = srv.address();
      srv.close(() => resolve(port));
    });
  });
}

async function waitForServer(url, { timeoutMs = 60000, intervalMs = 300, fetchFn = fetch } = {}) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      const res = await fetchFn(url);
      if (res.ok) return true;
    } catch {
      // ainda subindo
    }
    await new Promise((r) => setTimeout(r, intervalMs));
  }
  return false;
}

module.exports = { shellQuote, appleScriptString, backendCommand, freePort, waitForServer };
