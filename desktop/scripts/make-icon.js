// Gera icon/icon.icns a partir de icon/icon.svg (Electron desenha o SVG; sips e iconutil montam o .icns).
// Uso: npx electron scripts/make-icon.js
const { app, BrowserWindow } = require("electron");
const { execFileSync } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

const dir = path.resolve(__dirname, "..", "icon");
const svg = fs.readFileSync(path.join(dir, "icon.svg"), "utf8");

app.whenReady().then(async () => {
  const win = new BrowserWindow({ width: 1024, height: 1024, show: false, transparent: true, frame: false,
    useContentSize: true, webPreferences: { offscreen: true } });
  const html = `<html><body style="margin:0;background:transparent">${svg}</body></html>`;
  await win.loadURL(`data:text/html;charset=utf-8,${encodeURIComponent(html)}`);
  await new Promise((r) => setTimeout(r, 500));
  const img = (await win.webContents.capturePage()).resize({ width: 1024, height: 1024, quality: "best" });
  const png = path.join(dir, "icon-1024.png");
  fs.writeFileSync(png, img.toPNG());

  const set = fs.mkdtempSync(path.join(os.tmpdir(), "fakeloc-icon-")) + "/fakeloc.iconset";
  fs.mkdirSync(set);
  for (const size of [16, 32, 128, 256, 512]) {
    execFileSync("sips", ["-z", `${size}`, `${size}`, png, "--out", `${set}/icon_${size}x${size}.png`], { stdio: "ignore" });
    const x2 = size * 2;
    execFileSync("sips", ["-z", `${x2}`, `${x2}`, png, "--out", `${set}/icon_${size}x${size}@2x.png`], { stdio: "ignore" });
  }
  execFileSync("iconutil", ["-c", "icns", set, "-o", path.join(dir, "icon.icns")]);
  console.log(`Pronto: ${path.join(dir, "icon.icns")}`);
  app.quit();
});
