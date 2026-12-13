export type Theme = "light" | "dark";
export const THEME_KEY = "fakeloc-theme";

/** Escolha salva vence; sem escolha (ou valor inválido), segue o tema do sistema. */
export function initialTheme(stored: string | null, prefersDark: boolean): Theme {
  if (stored === "light" || stored === "dark") return stored;
  return prefersDark ? "dark" : "light";
}

export function nextTheme(t: Theme): Theme {
  return t === "dark" ? "light" : "dark";
}

function apply(t: Theme, button: HTMLButtonElement): void {
  document.documentElement.dataset.theme = t;
  button.textContent = t === "dark" ? "☀︎" : "☾";
  button.title = t === "dark" ? "Usar modo claro" : "Usar modo escuro";
  button.setAttribute("aria-label", button.title);
}

export function initThemeButton(button: HTMLButtonElement): void {
  let theme = initialTheme(localStorage.getItem(THEME_KEY), matchMedia("(prefers-color-scheme: dark)").matches);
  apply(theme, button);
  button.onclick = () => {
    theme = nextTheme(theme);
    localStorage.setItem(THEME_KEY, theme);
    apply(theme, button);
  };
}
