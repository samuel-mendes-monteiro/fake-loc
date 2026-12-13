import * as api from "./api";
import { flyTo } from "./map";
import type { Favorite } from "./types";

export interface FavoriteHandlers {
  onApply: (lat: number, lon: number) => Promise<void>;
  onError: (e: unknown) => void;
}

let list: HTMLElement;
let handlers: FavoriteHandlers;

export function initFavorites(el: HTMLElement, h: FavoriteHandlers): void {
  list = el;
  handlers = h;
  void refresh();
}

export async function refresh(): Promise<void> {
  try {
    render(await api.listFavorites());
  } catch (err) {
    handlers.onError(err);
  }
}

export async function save(lat: number, lon: number): Promise<void> {
  const name = window.prompt("Nome para este lugar:")?.trim();
  if (!name) return;
  try {
    await api.addFavorite(name.slice(0, 60), lat, lon);
    await refresh();
  } catch (err) {
    handlers.onError(err);
  }
}

function render(favs: Favorite[]): void {
  if (favs.length === 0) {
    const li = document.createElement("li");
    li.textContent = "Nenhum ainda. Clique no mapa e use \"Salvar este lugar\".";
    list.replaceChildren(li);
    return;
  }
  list.replaceChildren(...favs.map(item));
}

function item(f: Favorite): HTMLLIElement {
  const li = document.createElement("li");
  const name = document.createElement("span");
  name.className = "name";
  name.textContent = f.name;
  name.title = "Aplicar no iPhone";
  // Favorito aplica direto (o spec pede "aplicáveis com um clique").
  name.onclick = async () => {
    flyTo(f.lat, f.lon);
    await handlers.onApply(f.lat, f.lon);
  };
  const rename = document.createElement("button");
  rename.textContent = "Renomear";
  rename.onclick = async () => {
    const n = window.prompt("Novo nome:", f.name)?.trim();
    if (!n) return;
    try {
      await api.renameFavorite(f.id, n.slice(0, 60));
      await refresh();
    } catch (err) {
      handlers.onError(err);
    }
  };
  const remove = document.createElement("button");
  remove.textContent = "Remover";
  remove.onclick = async () => {
    if (!window.confirm(`Remover "${f.name}"?`)) return;
    try {
      await api.removeFavorite(f.id);
      await refresh();
    } catch (err) {
      handlers.onError(err);
    }
  };
  li.append(name, rename, remove);
  return li;
}
