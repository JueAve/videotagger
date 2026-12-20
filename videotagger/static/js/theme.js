// Hell/Dunkel: wird im <head> geladen, damit die Seite ohne Aufblitzen im richtigen Modus erscheint.
// Ohne eigene Wahl folgt die Darstellung der Systemeinstellung. Der Umschalter in der Menüleiste
// speichert die Wahl in der Datenbank (Einstellung „theme“), damit sie in jedem Browser und nach einem
// Portwechsel gilt. localStorage „vt-theme“ dient nur als schneller Zwischenspeicher für den Seitenaufbau.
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

function rememberTheme(theme) {
  try {
    if (theme === "dark" || theme === "light") localStorage.setItem(THEME_KEY, theme);
    else localStorage.removeItem(THEME_KEY);
    sessionTheme = null;
  } catch { sessionTheme = theme === "auto" ? null : theme; /* gilt dann nur für diese Seite */ }
}

function saveThemeSetting(theme) {
  return fetch("/api/settings", {
    method: "PUT",
    headers: { "Content-Type": "application/json", "Accept": "application/json" },
    body: JSON.stringify({ theme }),
  }).catch(() => { /* Server nicht erreichbar: Wahl bleibt wenigstens im Browser */ });
}

function toggleTheme() {
  const next = currentTheme() === "dark" ? "light" : "dark";
  rememberTheme(next);
  applyTheme();
  saveThemeSetting(next);
}

// Gespeicherte Wahl aus der Datenbank übernehmen. Eine ältere, nur im Browser gespeicherte Wahl
// wird einmalig in die Datenbank übertragen.
function syncThemeFromServer() {
  fetch("/api/settings", { headers: { "Accept": "application/json" } })
    .then(r => (r.ok ? r.json() : null))
    .then(s => {
      if (!s) return;
      const local = storedTheme();
      if (s.theme === "dark" || s.theme === "light") {
        if (s.theme !== local) { rememberTheme(s.theme); applyTheme(); }
      } else if (local) {
        saveThemeSetting(local);
      }
    })
    .catch(() => { /* ohne Server gilt der Zwischenspeicher */ });
}

// Systemwechsel übernehmen, solange keine eigene Wahl gespeichert ist
systemDark.addEventListener("change", applyTheme);
// Wahl in anderen offenen Tabs übernehmen
window.addEventListener("storage", e => { if (e.key === THEME_KEY) applyTheme(); });

applyTheme();
syncThemeFromServer();
