/** Theme handling for TBC MAX web (light & dark). */

export type ThemeMode = "light" | "dark";
const STORAGE_KEY = "tbcmax-web-theme";

export function currentTheme(): ThemeMode {
  if (typeof document === "undefined") return "dark";
  return document.documentElement.getAttribute("data-theme") === "light" ? "light" : "dark";
}

export function toggleTheme(): ThemeMode {
  const next: ThemeMode = currentTheme() === "dark" ? "light" : "dark";
  try { localStorage.setItem(STORAGE_KEY, next); } catch { /* ignore */ }
  document.documentElement.setAttribute("data-theme", next);
  return next;
}
