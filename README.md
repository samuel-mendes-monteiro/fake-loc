# Fake Loc

Simulate your iPhone's location from your Mac: a map where one click moves the device's GPS.

<sub>Formerly called **locsim**.</sub>

![Fake Loc in dark mode, with the simulated location on Avenida Paulista](docs/img/fakeloc-dark.jpg)

<sub>Screenshot made with a demo iPhone (`scripts/demo_server.py`). There is also a
[light mode version](docs/img/fakeloc-light.jpg).</sub>

## The problem

You can change your iPhone's location from a Mac with [pymobiledevice3](https://github.com/doronz88/pymobiledevice3),
but it takes a lot of work:

- opening **three terminals** and running long commands, in the right order, with `sudo`;
- copying coordinates from Google Maps and pasting them into the command;
- dealing with confusing errors (`TimeoutError`, the "Choose device" prompt, a tunnel that dies when the cable
  comes out);
- making sure you don't touch the wrong device (another iPhone on the same network also shows up in the list).

## The idea

**One command** that does all of that by itself and shows a **map**: click a place and the iPhone is there. No
copying coordinates, no extra terminals, and error messages that tell you what to do.

Fake Loc doesn't reinvent how to talk to the iPhone: it uses `pymobiledevice3` as a library and takes care of
what was missing, the user experience.

## What I built

- **Mac app** (Electron): opens with one click from Launchpad, asks for your Mac password and shows the map in
  its own window.
- **Web interface** (TypeScript + Vite + Leaflet): OpenStreetMap map, address search, favorites, a "back to real
  location" button and dark mode.
- **Status bar**, always visible: green only once the iPhone has confirmed the location, yellow while connecting,
  red when you need to act.
- **Python backend** (FastAPI): creates the tunnel to the iPhone (iOS 17+), mounts the developer disk image and
  sends the location, all through `pymobiledevice3`.
- **Automatic reconnection:** if the cable comes out and goes back in, Fake Loc rebuilds the connection and
  reapplies the last location.
- **iPhone picker:** with more than one iPhone on the cable, you can choose one and switch at any time.
- **USB cable only:** it never acts on devices connected over Wi-Fi, so it can't touch the wrong iPhone.
- **Secure by default:** it runs as root (the tunnel requires it), so it listens only on `127.0.0.1` and rejects
  requests coming from other websites.
- **Workarounds for two pymobiledevice3 bugs** found while testing with a real iPhone (the USB monitor died when
  the cable was pulled, and reconnecting got stuck on the old tunnel). Details in
  [docs/pymobiledevice3.md](docs/pymobiledevice3.md).
- **Tests:** 96 for the backend (with a fake iPhone), 18 for the frontend and 8 for the Mac app.

## Requirements

- macOS (where it was tested; nothing prevents Linux, but it hasn't been tested there).
- Python 3.14.
- iPhone on **iOS 17 or newer**, with **Developer Mode** turned on
  (Settings > Privacy & Security > Developer Mode).
- **USB cable.** Fake Loc never uses Wi-Fi.
- To build the frontend from source: Node.js 20+.

## Installation

```bash
git clone https://github.com/samuel-mendes-monteiro/fake-loc.git
cd fake-loc
python3.14 -m venv .venv
.venv/bin/pip install -e '.[dev]'
(cd web && npm install && npm run build)
```

## Mac app (step by step)

The app is for personal use and is built from the repository, so it needs the [installation](#installation)
above done first.

1. Install Fake Loc and build the interface (see [Installation](#installation)).
2. Install the app's dependencies (needs Node.js 20+):
   ```bash
   cd desktop
   npm install
   ```
3. Build the app. It is copied to `~/Applications/Fake Loc.app`, and a copy of Fake Loc is installed in
   `~/Library/Application Support/fakeloc/runtime`:
   ```bash
   npm run app
   ```
4. Connect the iPhone with the cable and unlock it.
5. Open **Fake Loc** from Launchpad or Spotlight (⌘ Space, "Fake Loc").
6. Type your Mac password in the system window. It is what allows creating the tunnel to the iPhone.
7. The map opens in the app window. Use it like the web page: click the map, then **"Ir para cá"** (go here).
8. To quit, close the window (or ⌘Q). If the simulated location is still active, the app asks whether you want
   to go back to your real location first.

How it works:

- **Port:** the app picks a free port by itself, so it doesn't matter if 8000 is taken.
- **Its own copy:** macOS blocks the root process from opening protected folders like `~/Documents`, even with
  the app allowed in Settings > Privacy. That's why the app doesn't run the repository's Python, but a copy
  installed in a folder that isn't protected.
- **Shutdown:** the Python server runs as root and stops by itself when the app closes, even if the app crashes.
- **Log:** at `~/Library/Logs/fakeloc.log`. It's the first place to look if something goes wrong.
- **Updating:** after a `git pull`, run `(cd web && npm run build)` and `(cd desktop && npm run app)`.

## Using it from the Terminal

```bash
sudo .venv/bin/fakeloc
```

The browser opens by itself. Click the map, then **"Ir para cá"** (go here); the bar turns green once the iPhone
confirms. Search for addresses, save favorites, and use **"Voltar à localização real"** (back to real location)
to undo.

| Option | What it does |
|---|---|
| `--port 8765` | uses another port (default is 8000) |
| `--udid <UDID>` | uses only this iPhone, if there is more than one on the cable |
| `--no-browser` | doesn't open the browser |

Favorites and settings live in `~/.fakeloc/config.json` (in your home folder, even when running with `sudo`).

## Warnings

- **It runs as root**, because creating the tunnel to the iPhone requires it. That's why the server listens
  **only on `127.0.0.1`** and rejects commands that don't come from Fake Loc's own page (protection against other
  websites open in your browser).
- **The simulated location stays active after you close Fake Loc.** It only goes back to normal with "Voltar à
  localização real" (back to real location) or by restarting the iPhone.
- The developer disk image is mounted again every time the iPhone restarts; Fake Loc does this by itself.

## Error messages

The interface is in Portuguese. This table lists what each message means.

| On screen | Meaning | What to do |
|---|---|---|
| Conecte o iPhone pelo cabo. | Connect the iPhone with the cable. | Plug in the USB cable. |
| Desbloqueie o iPhone e toque em Confiar. | Unlock the iPhone and tap Trust. | Unlock it and confirm "Trust This Computer". |
| Desbloqueie o iPhone para continuar. | Unlock the iPhone to continue. | Unlock the iPhone. |
| Ative o Modo de Desenvolvedor: Ajustes > Privacidade e Segurança > Modo de Desenvolvedor. | Turn on Developer Mode. | Use the "Mostrar opção no iPhone" (show option on iPhone) button and turn it on (the iPhone restarts). |
| Esta versão do iOS ainda não é suportada. | This iOS version isn't supported yet. | Fake Loc needs iOS 17 or newer. |
| A conexão com o iPhone caiu. Reconectando… | The connection to the iPhone dropped. Reconnecting… | Wait; Fake Loc reconnects by itself. |
| Rode com sudo: sudo fakeloc | Run with sudo. | Run the command with `sudo`. |

## Development

```bash
.venv/bin/pytest            # backend (uses a fake iPhone)
(cd web && npm test)        # frontend
FAKELOC_DEV=1 sudo -E .venv/bin/fakeloc --no-browser   # backend that accepts the Vite dev server
(cd web && npm run dev)     # frontend with hot reload on localhost:5173
(cd desktop && npm test)    # Mac app helpers
(cd desktop && npm start)   # Mac app without packaging
.venv/bin/python scripts/demo_server.py   # server with a fake iPhone on localhost:8766 (no sudo)
(cd desktop && npx electron scripts/screenshot.js)   # makes the README screenshots (with the demo running)
(cd desktop && npx electron scripts/make-icon.js)    # builds desktop/icon/icon.icns from icon.svg
```

The design is in [docs/superpowers/specs](docs/superpowers/specs/2026-12-12-fakeloc-design.md), the plan in
[docs/superpowers/plans](docs/superpowers/plans/2026-12-12-fakeloc.md) and the measurements with a real iPhone in
[docs/spike.md](docs/spike.md) (these documents are in Portuguese).

## Credits

Fake Loc is built on [pymobiledevice3](https://github.com/doronz88/pymobiledevice3), by doronz88 and
contributors (GPL-3.0): the tunnel, disk image mounting and location simulation come from it. What is used, what
was adapted, and the workarounds for library behavior are in [docs/pymobiledevice3.md](docs/pymobiledevice3.md).

Map: [Leaflet](https://leafletjs.com) with tiles and search from [OpenStreetMap](https://www.openstreetmap.org)
(Nominatim).

## License

GPL-3.0. See [LICENSE](LICENSE).
