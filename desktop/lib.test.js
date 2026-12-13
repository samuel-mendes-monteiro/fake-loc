const { test } = require("node:test");
const assert = require("node:assert/strict");
const { shellQuote, appleScriptString, backendCommand, waitForServer, freePort } = require("./lib");

test("shellQuote protege espaços e aspas simples", () => {
  assert.equal(shellQuote("/a b/c"), "'/a b/c'");
  assert.equal(shellQuote("it's"), "'it'\\''s'");
});

test("appleScriptString escapa barra e aspas", () => {
  assert.equal(appleScriptString('a "b" \\c'), '"a \\"b\\" \\\\c"');
});

test("backendCommand roda o locsim do repositório em segundo plano, com log e SUDO_USER", () => {
  const cmd = backendCommand({
    locsim: "/repo/.venv/bin/locsim",
    port: 8123,
    parentPid: 999,
    user: "ana",
    logPath: "/Users/ana/Library/Logs/locsim.log",
  });
  assert.equal(
    cmd,
    "SUDO_USER='ana' '/repo/.venv/bin/locsim' --port 8123 --no-browser --parent-pid 999" +
      " > '/Users/ana/Library/Logs/locsim.log' 2>&1 &",
  );
});

test("waitForServer espera o servidor responder", async () => {
  let calls = 0;
  const fakeFetch = async () => {
    calls += 1;
    if (calls < 3) throw new Error("ECONNREFUSED");
    return { ok: true };
  };
  assert.equal(await waitForServer("http://x", { timeoutMs: 1000, intervalMs: 1, fetchFn: fakeFetch }), true);
  assert.equal(calls, 3);
});

test("waitForServer desiste depois do tempo limite", async () => {
  const fakeFetch = async () => {
    throw new Error("ECONNREFUSED");
  };
  assert.equal(await waitForServer("http://x", { timeoutMs: 30, intervalMs: 5, fetchFn: fakeFetch }), false);
});

test("freePort devolve uma porta livre em 127.0.0.1", async () => {
  const port = await freePort();
  assert.ok(Number.isInteger(port) && port > 1024);
});
