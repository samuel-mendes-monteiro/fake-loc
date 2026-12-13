// Gera locsim.app para este Mac e copia para ~/Applications.
//
// O app não roda o Python do repositório: se o projeto estiver numa pasta protegida (como ~/Documents), o macOS
// bloqueia o processo root que a janela de senha inicia, mesmo com o locsim liberado nos Ajustes. Por isso o
// locsim é instalado numa cópia própria em ~/Library/Application Support/locsim/runtime, fora das pastas protegidas.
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

const runtime = path.join(os.homedir(), "Library", "Application Support", "locsim", "runtime");
const venvPython = path.join(repo, ".venv", "bin", "python");
const dist = path.join(repo, "dist");
console.log("Gerando o pacote do locsim…");
fs.rmSync(dist, { recursive: true, force: true });
execFileSync(venvPython, ["-m", "build", "-w", "-o", dist], { cwd: repo, stdio: "inherit" });
const wheel = fs.readdirSync(dist).find((f) => f.endsWith(".whl"));
console.log(`Instalando em ${runtime}…`);
fs.rmSync(runtime, { recursive: true, force: true });
// mesmo Python do .venv do repositório (o venv aponta para o Python do sistema, fora das pastas protegidas)
const basePython = execFileSync(venvPython, ["-c", "import sys; print(sys._base_executable)"]).toString().trim();
execFileSync(basePython, ["-m", "venv", runtime], { stdio: "inherit" });
execFileSync(path.join(runtime, "bin", "pip"), ["install", "-q", path.join(dist, wheel)], { stdio: "inherit" });
run("npx", [
  "electron-packager", ".", "locsim",
  "--platform=darwin", `--arch=${process.arch}`,
  "--out=dist", "--overwrite",
  "--app-bundle-id=io.github.samuel-mendes-monteiro.locsim",
  "--icon=icon/icon.icns",
  "--ignore=^/dist", "--ignore=^/scripts", "--ignore=^/icon", "--ignore=\\.test\\.js$",
]);
const built = path.join(desktop, "dist", `locsim-darwin-${process.arch}`, "locsim.app");
run("codesign", ["--force", "--deep", "--sign", "-", built]); // assinatura local (ad hoc), exigida no Apple Silicon

const dest = path.join(os.homedir(), "Applications", "locsim.app");
fs.mkdirSync(path.dirname(dest), { recursive: true });
fs.rmSync(dest, { recursive: true, force: true });
fs.cpSync(built, dest, { recursive: true, verbatimSymlinks: true });
console.log(`\nPronto: ${dest}\nAbra pelo Launchpad ou pelo Spotlight (⌘ espaço, "locsim").`);
