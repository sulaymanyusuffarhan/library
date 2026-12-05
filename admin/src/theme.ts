/** Material 3 theme handling for the staff portal (light & dark).
 *  Persisted in localStorage; falls back to prefers-color-scheme. */

export type ThemeMode = "light" | "dark";
const STORAGE_KEY = "tbcmax-admin-theme";

function readStored(): ThemeMode | null {
  try {
    const v = localStorage.getItem(STORAGE_KEY);
    return v === "light" || v === "dark" ? v : null;
  } catch {
    return null;
  }
}

function preferred(): ThemeMode {
  const stored = readStored();
  if (stored) return stored;
  if (typeof window !== "undefined" && window.matchMedia("(prefers-color-scheme: light)").matches) {
    return "light";
  }
  return "dark";
}

export function currentTheme(): ThemeMode {
  if (typeof document === "undefined") return "dark";
  const v = document.documentElement.getAttribute("data-theme");
  return v === "light" ? "light" : "dark";
}

export function setTheme(mode: ThemeMode) {
  try { localStorage.setItem(STORAGE_KEY, mode); } catch { /* ignore */ }
  document.documentElement.setAttribute("data-theme", mode);
}

export function toggleTheme(): ThemeMode {
  const next: ThemeMode = currentTheme() === "dark" ? "light" : "dark";
  setTheme(next);
  return next;
}

export function initTheme() {
  setTheme(preferred());
}
