import { describe, expect, it } from "vitest";
import { chooserView, statusView } from "./status";
import type { Status } from "./types";

const DEV = { udid: "U", name: "iPhone de Samuel", model: "iPhone 14 Pro", ios_version: "27.2.1" };
const base: Status = { state: "pronto", device: DEV, location: null, error: null, candidates: [], last_applied: null };

describe("statusView", () => {
  it("sem aparelho: cinza com a mensagem do erro", () => {
    const v = statusView({ ...base, state: "sem_aparelho", device: null,
      error: { code: "NO_DEVICE", message: "Conecte o iPhone pelo cabo.", action: null } });
    expect(v).toEqual({ color: "gray", text: "Conecte o iPhone pelo cabo.", deviceLabel: null });
  });
  it("escolhendo aparelho", () => {
    expect(statusView({ ...base, state: "escolhendo_aparelho", device: null }))
      .toMatchObject({ color: "yellow", text: "Escolha qual iPhone usar." });
  });
  it("conectando túnel", () => {
    expect(statusView({ ...base, state: "conectando_tunel" })).toMatchObject({ color: "yellow", text: "Conectando ao iPhone…" });
  });
  it("conectando túnel depois de queda mostra o motivo", () => {
    const v = statusView({ ...base, state: "conectando_tunel",
      error: { code: "DISCONNECTED", message: "A conexão com o iPhone caiu. Reconectando…", action: null } });
    expect(v).toMatchObject({ color: "yellow", text: "A conexão com o iPhone caiu. Reconectando…" });
  });
  it("montando imagem", () => {
    expect(statusView({ ...base, state: "montando_imagem" }))
      .toMatchObject({ color: "yellow", text: "Preparando o iPhone (imagem de desenvolvedor)…" });
  });
  it("pronto", () => {
    expect(statusView(base)).toMatchObject({ color: "yellow", text: "Pronto. Localização real (ou a de uma sessão anterior)." });
  });
  it("localização ativa: verde com 5 casas", () => {
    expect(statusView({ ...base, state: "localizacao_ativa", location: { lat: -15.7939123, lon: -47.88 } }))
      .toMatchObject({ color: "green", text: "Localização simulada ativa: -15.79391, -47.88000" });
  });
  it("erro: vermelho com a mensagem", () => {
    const v = statusView({ ...base, state: "erro",
      error: { code: "NOT_TRUSTED", message: "Desbloqueie o iPhone e toque em Confiar.", action: null } });
    expect(v).toMatchObject({ color: "red", text: "Desbloqueie o iPhone e toque em Confiar." });
  });
  it("deviceLabel junta nome, modelo e iOS", () => {
    expect(statusView(base).deviceLabel).toBe("iPhone de Samuel · iPhone 14 Pro · iOS 27.2.1");
  });
});

describe("chooserView", () => {
  const A = { udid: "A", name: "iPhone de Ana", model: "iPhone 14 Pro", ios_version: "27.2.1" };
  const B = { udid: "B", name: "iPhone de Bia", model: "iPhone 15", ios_version: "27.1" };
  const st = (over: Partial<Status>): Status => ({
    state: "pronto", device: null, location: null, error: null, candidates: [], last_applied: null, ...over,
  });

  it("escondido com um iPhone só", () => {
    expect(chooserView(st({ device: A, candidates: [A] })).visible).toBe(false);
  });
  it("visível com dois iPhones, mesmo já usando um", () => {
    const v = chooserView(st({ state: "localizacao_ativa", device: A, candidates: [A, B] }));
    expect(v.visible).toBe(true);
    expect(v.items).toEqual([
      { udid: "A", label: "iPhone de Ana (iPhone 14 Pro)", current: true },
      { udid: "B", label: "iPhone de Bia (iPhone 15)", current: false },
    ]);
  });
  it("na escolha inicial, nenhum é o atual", () => {
    const v = chooserView(st({ state: "escolhendo_aparelho", candidates: [A, B] }));
    expect(v.visible).toBe(true);
    expect(v.items.every((i) => !i.current)).toBe(true);
  });
});
