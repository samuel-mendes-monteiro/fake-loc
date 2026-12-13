import type { ErrorBody, Favorite, Place, Status } from "./types";

export class ApiError extends Error {
  constructor(public code: string, message: string, public action: string | null) {
    super(message);
  }
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  let resp: Response;
  try {
    resp = await fetch(path, {
      method,
      headers: body === undefined ? {} : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError("OFFLINE", "O fakeloc não está respondendo. Ele ainda está rodando no terminal?", null);
  }
  if (resp.status === 204) return undefined as T;
  const data = await resp.json().catch(() => null);
  if (!resp.ok) {
    const err = (data ?? {}) as Partial<ErrorBody>;
    throw new ApiError(err.code ?? "HTTP_" + resp.status, err.message ?? "Erro inesperado.", err.action ?? null);
  }
  return data as T;
}

export const getStatus = () => request<Status>("GET", "/api/status");
export const setLocation = (lat: number, lon: number) => request<Status>("POST", "/api/location", { lat, lon });
export const clearLocation = () => request<Status>("DELETE", "/api/location");
export const chooseDevice = (udid: string) => request<Status>("POST", "/api/device", { udid });
export const revealDeveloperMode = () => request<void>("POST", "/api/device/reveal-developer-mode");
export const search = (q: string) => request<Place[]>("GET", "/api/search?q=" + encodeURIComponent(q));
export const listFavorites = () => request<Favorite[]>("GET", "/api/favorites");
export const addFavorite = (name: string, lat: number, lon: number) =>
  request<Favorite>("POST", "/api/favorites", { name, lat, lon });
export const renameFavorite = (id: string, name: string) =>
  request<Favorite>("PATCH", `/api/favorites/${encodeURIComponent(id)}`, { name });
export const removeFavorite = (id: string) => request<void>("DELETE", `/api/favorites/${encodeURIComponent(id)}`);

/** Recebe o status pelo WebSocket; reconecta a cada 2 s se cair. Devolve uma função para parar. */
export function connectStatus(onStatus: (s: Status) => void, onOffline: () => void): () => void {
  let ws: WebSocket | null = null;
  let stopped = false;
  let timer: number | undefined;
  const open = () => {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    ws = new WebSocket(`${proto}://${location.host}/ws`);
    ws.onmessage = (ev) => onStatus(JSON.parse(ev.data) as Status);
    ws.onclose = () => {
      if (stopped) return;
      onOffline();
      timer = window.setTimeout(open, 2000);
    };
  };
  open();
  return () => {
    stopped = true;
    window.clearTimeout(timer);
    ws?.close();
  };
}
