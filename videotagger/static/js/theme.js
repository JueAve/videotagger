// Hell/Dunkel: wird im <head> geladen, damit die Seite ohne Aufblitzen im richtigen Modus erscheint.
// Ohne eigene Wahl folgt die Darstellung der Systemeinstellung; der Umschalter in der Menüleiste
// speichert die Wahl im Browser (localStorage „vt-theme“).
"use strict";

const THEME_KEY = "vt-theme";
const systemDark = window.matchMedia("(prefers-color-scheme: dark)");

let sessionTheme = null; // Ersatz, falls der Browser keinen localStorage erlaubt

function storedTheme() {
  if (sessionTheme) return sessionTheme;
  try {
    const t = localStorage.getItem(THEME_KEY);
    return t === "dark" || t === "light" ? t : null;
  } catch { return null; }
}

function currentTheme() {
  return storedTheme() || (systemDark.matches ? "dark" : "light");
}

function applyTheme() {
  const theme = currentTheme();
  document.documentElement.dataset.theme = theme;
  const btn = document.getElementById("theme-toggle");
  if (btn) {
    const label = theme === "dark" ? "Hellen Modus einschalten" : "Dunklen Modus einschalten";
    btn.title = label;
    btn.setAttribute("aria-label", label);
    btn.setAttribute("aria-pressed", theme === "dark" ? "true" : "false");
  }
}

function toggleTheme() {
  const next = currentTheme() === "dark" ? "light" : "dark";
  try { localStorage.setItem(THEME_KEY, next); } catch { sessionTheme = next; /* gilt dann nur für diese Seite */ }
  applyTheme();
}

// Systemwechsel übernehmen, solange keine eigene Wahl gespeichert ist
systemDark.addEventListener("change", applyTheme);
// Wahl in anderen offenen Tabs übernehmen
window.addEventListener("storage", e => { if (e.key === THEME_KEY) applyTheme(); });

applyTheme();
