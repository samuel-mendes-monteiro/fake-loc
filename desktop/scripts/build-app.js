// Gera locsim.app para este Mac e copia para ~/Applications.
// O app usa o Python do repositório, então o caminho dele é gravado em repo.json.
const { execFileSync } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

const desktop = path.resolve(__dirname, "..");
const repo = path.resolve(desktop, "..");
const run = (cmd, args) => execFileSync(cmd, args, { cwd: desktop, stdio: "inherit" });

if (!fs.existsSync(path.join(repo, ".venv", "bin", "locsim"))) {
  console.error("Instale o locsim primeiro (veja o README): falta .venv/bin/locsim");
  process.exit(1);
}
if (!fs.existsSync(path.join(repo, "src", "locsim", "static", "index.html"))) {
  console.error("Compile a interface primeiro: (cd web && npm install && npm run build)");
  process.exit(1);
}

fs.writeFileSync(path.join(desktop, "repo.json"), JSON.stringify({ root: repo }, null, 2) + "\n");
run("npx", [
  "electron-packager", ".", "locsim",
  "--platform=darwin", `--arch=${process.arch}`,
  "--out=dist", "--overwrite",
  "--app-bundle-id=io.github.samuel-mendes-monteiro.locsim",
  "--ignore=^/dist", "--ignore=^/scripts", "--ignore=\\.test\\.js$",
]);
const built = path.join(desktop, "dist", `locsim-darwin-${process.arch}`, "locsim.app");
run("codesign", ["--force", "--deep", "--sign", "-", built]); // assinatura local (ad hoc), exigida no Apple Silicon

const dest = path.join(os.homedir(), "Applications", "locsim.app");
fs.mkdirSync(path.dirname(dest), { recursive: true });
fs.rmSync(dest, { recursive: true, force: true });
fs.cpSync(built, dest, { recursive: true, verbatimSymlinks: true });
console.log(`\nPronto: ${dest}\nAbra pelo Launchpad ou pelo Spotlight (⌘ espaço, "locsim").`);
