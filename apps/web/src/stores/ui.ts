import { create } from "zustand";

export type Theme = "system" | "light" | "dark";
const KEY = "civic-theme";

export function applyTheme(theme: Theme, root: HTMLElement = document.documentElement) {
  if (theme === "system") root.removeAttribute("data-theme");
  else root.setAttribute("data-theme", theme);
}

type UiState = { theme: Theme; setTheme: (t: Theme) => void; hydrate: () => void };

export const useUi = create<UiState>((set) => ({
  theme: "system",
  setTheme: (theme) => {
    try {
      if (theme === "system") localStorage.removeItem(KEY);
      else localStorage.setItem(KEY, theme);
    } catch {
      /* storage may be blocked; the theme still applies for this visit */
    }
    applyTheme(theme);
    set({ theme });
  },
  hydrate: () => {
    let stored: string | null = null;
    try {
      stored = localStorage.getItem(KEY);
    } catch {
      /* ignore */
    }
    set({ theme: stored === "light" || stored === "dark" ? stored : "system" });
  },
}));

/** Inline script run before paint so a stored theme never flashes the wrong colours. */
export const NO_FLASH_SCRIPT = `try{var t=localStorage.getItem("${KEY}");if(t==="light"||t==="dark")document.documentElement.setAttribute("data-theme",t)}catch(e){}`;
