import L from "leaflet";
import "leaflet/dist/leaflet.css";
import type { Loc } from "./types";

const BRASILIA: Loc = { lat: -15.7939, lon: -47.8828 };

export interface MapHandlers {
  onGo: (lat: number, lon: number) => void;
  onSave: (lat: number, lon: number) => void;
}

let map: L.Map;
let candidate: L.CircleMarker | null = null;
let active: L.CircleMarker | null = null;
let handlers: MapHandlers;

export function initMap(el: HTMLElement, start: Loc | null, h: MapHandlers): void {
  handlers = h;
  const c = start ?? BRASILIA;
  map = L.map(el).setView([c.lat, c.lon], 14);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
  }).addTo(map);
  map.on("click", (e: L.LeafletMouseEvent) => placeCandidate(e.latlng.lat, e.latlng.lng));
}

/** Marcador provisório: só muda o iPhone quando o usuário clica em "Ir para cá". */
export function placeCandidate(lat: number, lon: number, label?: string): void {
  candidate?.remove();
  candidate = L.circleMarker([lat, lon], { radius: 9, color: "#2563eb", fillOpacity: 0.4 }).addTo(map);
  const box = document.createElement("div");
  box.className = "popup";
  if (label) {
    const p = document.createElement("p");
    p.textContent = label;
    box.append(p);
  }
  const coords = document.createElement("p");
  coords.className = "coords";
  coords.textContent = `${lat.toFixed(5)}, ${lon.toFixed(5)}`;
  const go = document.createElement("button");
  go.textContent = "Ir para cá";
  go.className = "primary";
  go.onclick = () => handlers.onGo(lat, lon);
  const save = document.createElement("button");
  save.textContent = "Salvar este lugar";
  save.onclick = () => handlers.onSave(lat, lon);
  box.append(coords, go, save);
  candidate.bindPopup(box).openPopup();
}

export function clearCandidate(): void {
  candidate?.remove();
  candidate = null;
}

/** Marcador da localização confirmada pelo iPhone (vem do status, nunca do clique). */
export function showActive(loc: Loc | null): void {
  active?.remove();
  active = null;
  if (loc) {
    active = L.circleMarker([loc.lat, loc.lon], { radius: 10, color: "#16a34a", fillOpacity: 0.8 })
      .addTo(map)
      .bindTooltip("iPhone está aqui");
  }
}

export function flyTo(lat: number, lon: number): void {
  map.flyTo([lat, lon], Math.max(map.getZoom(), 15));
}

export function candidateOrActive(): Loc | null {
  if (candidate) {
    const p = candidate.getLatLng();
    return { lat: p.lat, lon: p.lng };
  }
  if (active) {
    const p = active.getLatLng();
    return { lat: p.lat, lon: p.lng };
  }
  return null;
}
