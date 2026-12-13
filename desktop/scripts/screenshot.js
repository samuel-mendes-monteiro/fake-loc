// Gera as imagens do README a partir do servidor de demonstração (scripts/demo_server.py, iPhone falso).
// Uso: npx electron scripts/screenshot.js
const { app, BrowserWindow } = require("electron");
const fs = require("node:fs");
const path = require("node:path");

const URL = "http://127.0.0.1:8766/";
const OUT = path.resolve(__dirname, "..", "..", "docs", "img");

app.whenReady().then(async () => {
  const win = new BrowserWindow({ width: 1280, height: 800, show: false, useContentSize: true });
  fs.mkdirSync(OUT, { recursive: true });
  for (const theme of ["light", "dark"]) {
    await win.loadURL(URL);
    await win.webContents.executeJavaScript(`localStorage.setItem("fakeloc-theme", "${theme}")`);
    await win.loadURL(URL);
    await new Promise((r) => setTimeout(r, 4000)); // tiles do mapa
    const img = await win.webContents.capturePage();
    fs.writeFileSync(path.join(OUT, `fakeloc-${theme}.jpg`), img.resize({ width: 1600 }).toJPEG(82));
  }
  app.quit();
});
