import { describe, expect, it } from "vitest";
import { initialTheme, nextTheme, THEME_KEY } from "./theme";

describe("tema", () => {
  it("sem escolha salva, segue o sistema", () => {
    expect(initialTheme(null, true)).toBe("dark");
    expect(initialTheme(null, false)).toBe("light");
  });
  it("escolha salva vence o sistema", () => {
    expect(initialTheme("light", true)).toBe("light");
    expect(initialTheme("dark", false)).toBe("dark");
  });
  it("valor salvo inválido é ignorado", () => {
    expect(initialTheme("roxo", true)).toBe("dark");
  });
  it("alterna entre claro e escuro", () => {
    expect(nextTheme("light")).toBe("dark");
    expect(nextTheme("dark")).toBe("light");
  });
  it("chave do localStorage", () => {
    expect(THEME_KEY).toBe("fakeloc-theme");
  });
});
