import type { Status } from "./types";

export type Color = "green" | "yellow" | "red" | "gray";

export interface StatusView {
  color: Color;
  text: string;
  deviceLabel: string | null;
}

export function statusView(s: Status): StatusView {
  const deviceLabel = s.device ? `${s.device.name} · ${s.device.model} · iOS ${s.device.ios_version}` : null;
  const view = (color: Color, text: string): StatusView => ({ color, text, deviceLabel });
  switch (s.state) {
    case "sem_aparelho":
      return view("gray", s.error?.message ?? "Conecte o iPhone pelo cabo.");
    case "escolhendo_aparelho":
      return view("yellow", "Escolha qual iPhone usar.");
    case "conectando_tunel":
      return view("yellow", s.error?.message ?? "Conectando ao iPhone…");
    case "montando_imagem":
      return view("yellow", "Preparando o iPhone (imagem de desenvolvedor)…");
    case "pronto":
      return view("yellow", "Pronto. Localização real (ou a de uma sessão anterior).");
    case "localizacao_ativa": {
      const loc = s.location!;
      return view("green", `Localização simulada ativa: ${loc.lat.toFixed(5)}, ${loc.lon.toFixed(5)}`);
    }
    case "erro":
      return view("red", s.error?.message ?? "Erro desconhecido.");
  }
}

export interface ChooserItem {
  udid: string;
  label: string;
  current: boolean;
}

/** Seletor de iPhone: aparece sempre que houver mais de um no cabo, para dar para trocar a qualquer momento. */
export function chooserView(s: Status): { visible: boolean; items: ChooserItem[] } {
  const items = s.candidates.map((d) => ({
    udid: d.udid,
    label: `${d.name} (${d.model})`,
    current: s.device?.udid === d.udid,
  }));
  return { visible: items.length > 1, items };
}
