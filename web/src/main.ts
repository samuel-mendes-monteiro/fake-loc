import * as api from "./api";
import { ApiError } from "./api";
import * as favorites from "./favorites";
import { clearCandidate, initMap, showActive } from "./map";
import { initSearch } from "./search";
import { initThemeButton } from "./theme";
import { chooserView, statusView } from "./status";
import type { Status } from "./types";
import "./style.css";

const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;

let toastTimer: number | undefined;
export function showError(err: unknown): void {
  const toast = $("toast");
  toast.textContent = err instanceof ApiError ? err.message : "Erro inesperado.";
  toast.hidden = false;
  window.clearTimeout(toastTimer);
  toastTimer = window.setTimeout(() => (toast.hidden = true), 6000);
}

function render(s: Status): void {
  const v = statusView(s);
  $("status").className = `status ${v.color}`;
  $("status-text").textContent = v.text;
  $("status-device").textContent = v.deviceLabel ?? "";
  $("reveal").hidden = s.error?.action !== "reveal_developer_mode";
  ($("clear") as HTMLButtonElement).disabled = s.state !== "localizacao_ativa";
  showActive(s.state === "localizacao_ativa" ? s.location : null);

  const chooser = chooserView(s);
  const choose = $("choose");
  choose.hidden = !chooser.visible;
  const label = document.createElement("span");
  label.className = "choose-label";
  label.textContent = "iPhone:";
  choose.replaceChildren(
    label,
    ...chooser.items.map((item) => {
      const b = document.createElement("button");
      b.textContent = item.label;
      if (item.current) {
        b.className = "primary";
        b.disabled = true;
        b.title = "Em uso";
      } else {
        b.onclick = () => api.chooseDevice(item.udid).catch(showError);
      }
      return b;
    }),
  );
}

export async function goTo(lat: number, lon: number): Promise<void> {
  try {
    render(await api.setLocation(lat, lon));
    clearCandidate();
  } catch (err) {
    showError(err);
  }
}

async function main(): Promise<void> {
  initThemeButton($("theme") as HTMLButtonElement);
  const first = await api.getStatus().catch(() => null);
  initMap($("map"), first?.location ?? first?.last_applied ?? null, {
    onGo: goTo,
    onSave: (lat, lon) => void favorites.save(lat, lon),
  });
  if (first) render(first);

  initSearch($("search") as HTMLInputElement, $("results"), showError);
  favorites.initFavorites($("favorites"), { onApply: goTo, onError: showError });

  $("reveal").onclick = () => api.revealDeveloperMode().catch(showError);
  $("clear").onclick = () => api.clearLocation().then(render).catch(showError);

  api.connectStatus(render, () => {
    $("status").className = "status red";
    $("status-text").textContent = "O Fake Loc não está respondendo. Ele ainda está rodando no terminal?";
  });
}

void main();
