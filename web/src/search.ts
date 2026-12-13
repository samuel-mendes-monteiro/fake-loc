import * as api from "./api";
import { debounce } from "./debounce";
import { flyTo, placeCandidate } from "./map";

const MIN_CHARS = 3;

/** Busca com debounce de 500 ms. Escolher um resultado só marca o lugar: ainda precisa de "Ir para cá". */
export function initSearch(input: HTMLInputElement, list: HTMLElement, onError: (e: unknown) => void): void {
  let lastQuery = "";
  const run = debounce(async (q: string) => {
    lastQuery = q;
    if (q.length < MIN_CHARS) {
      list.replaceChildren();
      return;
    }
    try {
      const places = await api.search(q);
      if (q !== lastQuery) return; // resposta atrasada de uma busca antiga
      list.replaceChildren(
        ...places.map((p) => {
          const li = document.createElement("li");
          const name = document.createElement("span");
          name.className = "name";
          name.textContent = p.name;
          name.onclick = () => {
            placeCandidate(p.lat, p.lon, p.name);
            flyTo(p.lat, p.lon);
          };
          li.append(name);
          return li;
        }),
      );
      if (places.length === 0) {
        const li = document.createElement("li");
        li.textContent = "Nada encontrado.";
        list.append(li);
      }
    } catch (err) {
      onError(err);
    }
  }, 500);
  input.addEventListener("input", () => run(input.value.trim()));
}
