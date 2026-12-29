// Gemeinsame Hilfsfunktionen für alle Seiten
"use strict";

// Die Skripte stehen am Ende der Seite: Texte einsetzen, bevor die Seite sie weiterverwendet
translatePage();

class ApiError extends Error {
  constructor(status, data) {
    super((data && data.error) || t("common.error_status", { status }));
    this.status = status;
    this.data = data || {};
  }
}

async function api(method, url, body) {
  const opts = { method, headers: { "Accept": "application/json" } };
  if (method !== "GET") {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body === undefined ? {} : body);
  }
  const res = await fetch(url, opts);
  let data = null;
  const text = await res.text();
  if (text) {
    try { data = JSON.parse(text); } catch { data = { error: text }; }
  }
  if (!res.ok) {
    let err = data;
    if (data && Array.isArray(data.detail)) {
      err = { error: t("common.invalid_input", { details: data.detail.map(d => d.msg).join(", ") }) };
    }
    throw new ApiError(res.status, err);
  }
  return data;
}

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, c => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

function fmtDuration(sec) {
  if (sec == null || isNaN(sec)) return "–";
  sec = Math.max(0, Math.floor(sec));
  const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
  const pad = n => String(n).padStart(2, "0");
  return h > 0 ? `${h}:${pad(m)}:${pad(s)}` : `${m}:${pad(s)}`;
}

function fmtDate(iso) {
  if (!iso) return "–";
  const d = new Date(iso);
  return d.toLocaleDateString(LOCALE, { year: "numeric", month: "2-digit", day: "2-digit" });
}

function fmtSize(bytes) {
  if (bytes == null) return "–";
  const units = t("common.size_units").split(" ");
  let i = 0, v = bytes;
  while (v >= 1024 && i < units.length - 1) { v /= 1024; i++; }
  return `${v.toLocaleString(LOCALE, { maximumFractionDigits: i ? 1 : 0 })} ${units[i]}`;
}

function fmtNumber(n) {
  return Number(n || 0).toLocaleString(LOCALE);
}

function $(sel, root = document) { return root.querySelector(sel); }

function toast(message, isError = false) {
  const el = document.createElement("div");
  el.className = "toast" + (isError ? " error" : "");
  el.textContent = message;
  document.body.appendChild(el);
  setTimeout(() => el.remove(), isError ? 6000 : 3000);
}

function showError(err) {
  console.error(err);
  toast(err.message || String(err), true);
}

/**
 * Dialog mit frei wählbaren Schaltflächen. Gibt den Wert der gewählten
 * Schaltfläche zurück, bei Abbruch null. Mit input: {value} gibt es ein Eingabefeld.
 */
function choose({ title, text = "", buttons, input = null }) {
  return new Promise(resolve => {
    const dlg = document.createElement("dialog");
    dlg.innerHTML = `<h3>${esc(title)}</h3>${text ? `<p>${esc(text)}</p>` : ""}` +
      (input ? `<input type="text" maxlength="${input.maxlength || 500}">` : "") +
      `<div class="buttons"></div>`;
    const field = dlg.querySelector("input");
    if (field) field.value = input.value || "";
    const box = dlg.querySelector(".buttons");
    let result = null;
    for (const b of buttons) {
      const btn = document.createElement("button");
      btn.textContent = b.label;
      if (b.className) btn.className = b.className;
      btn.addEventListener("click", () => {
        result = b.value === undefined ? null : (field && b.value === true ? field.value : b.value);
        dlg.close();
      });
      box.appendChild(btn);
    }
    if (field) {
      field.addEventListener("keydown", e => {
        if (e.key === "Enter") {
          e.preventDefault();
          const def = buttons.find(b => b.value === true);
          if (def) { result = field.value; dlg.close(); }
        }
      });
    }
    dlg.addEventListener("close", () => { dlg.remove(); resolve(result); });
    document.body.appendChild(dlg);
    dlg.showModal();
    (field || box.querySelector("button.primary") || box.lastChild).focus();
    if (field) field.select();
  });
}

async function confirmBox(title, text, okLabel = t("common.ok"), danger = false) {
  const r = await choose({
    title, text,
    buttons: [
      { label: t("common.cancel"), value: null },
      { label: okLabel, value: true, className: danger ? "primary danger" : "primary" },
    ],
  });
  return r === true;
}

function promptBox(title, value = "", text = "", okLabel = t("common.apply")) {
  return choose({
    title, text, input: { value },
    buttons: [{ label: t("common.cancel"), value: null }, { label: okLabel, value: true, className: "primary" }],
  });
}

// Zuletzt verwendete Tags (Player und Mehrfachauswahl)
// Original nach dem Schneiden (Einstellungen und Player): trash, backup oder permanent.
// Gespeichert in den beiden Einstellungen cut_backup und cut_trash, die Sicherheitskopie hat Vorrang.
function cutOriginal() {
  return $("input[name=cut-original]:checked").value;
}

function showCutOriginal(s) {
  const choice = s.cut_backup ? "backup" : s.cut_trash === false ? "permanent" : "trash";
  $(`input[name=cut-original][value=${choice}]`).checked = true;
}

function onCutOriginalChange(saved = () => {}) {
  for (const radio of document.querySelectorAll("input[name=cut-original]")) {
    radio.addEventListener("change", async () => {
      const choice = radio.value;
      try {
        await api("PUT", "/api/settings", { cut_backup: choice === "backup", cut_trash: choice !== "permanent" });
        saved(choice);
      } catch (err) {
        showError(err);
        // Wieder anzeigen, was wirklich gespeichert ist; sonst die sichere Wahl
        showCutOriginal(await api("GET", "/api/settings").catch(() => ({})));
      }
    });
  }
}

const RECENT_KEY = "vt-recent-tags";

function recentIds() {
  try { return JSON.parse(localStorage.getItem(RECENT_KEY) || "[]"); } catch { return []; }
}

// Sortiert Tags so, dass die Kennungen aus `firstIds` in deren Reihenfolge vorne stehen
function usageOrder(tags, firstIds) {
  const rank = id => { const i = firstIds.indexOf(id); return i < 0 ? firstIds.length : i; };
  return [...tags].sort((a, b) => rank(a.id) - rank(b.id));
}

// Merkt sich Tags als zuletzt verwendet; der erste Tag der Liste steht danach ganz vorne
function rememberRecent(tags) {
  const ids = [...tags.map(t => t.id), ...recentIds().filter(id => !tags.some(t => t.id === id))];
  localStorage.setItem(RECENT_KEY, JSON.stringify(ids.slice(0, 40)));
}

function renderNav(active) {
  const links = [
    ["index", "/", t("nav.dashboard")],
    ["search", "/search.html", t("nav.search")],
    ["tags", "/tags.html", t("nav.tags")],
    ["settings", "/settings.html", t("nav.settings")],
  ];
  const header = document.createElement("header");
  header.className = "nav";
  header.innerHTML =
    `<a class="brand" href="/"><span class="logo"><svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><path d="M3 1.8v10.4L12 7z" fill="#fff"/></svg></span>VideoTagger</a><nav>` +
    links.map(([k, href, label]) => `<a href="${href}" class="${k === active ? "active" : ""}">${esc(label)}</a>`).join("") +
    `</nav><span class="spacer"></span><span class="version" id="app-version"></span>` +
    `<button type="button" class="theme-toggle" id="theme-toggle">` +
    `<svg class="moon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20.5 14.5A8.5 8.5 0 1 1 9.5 3.5a7 7 0 0 0 11 11z"/></svg>` +
    `<svg class="sun" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4"/></svg>` +
    `</button>`;
  document.body.prepend(header);
  $("#theme-toggle").addEventListener("click", toggleTheme);
  applyTheme();
  systemInfo().then(sys => {
    const v = $("#app-version");
    v.textContent = sys.version;
    v.title = t("nav.version", { version: sys.version });
  }).catch(() => { /* Versionsanzeige ist optional */ });
}

// /api/system nur einmal pro Seite abfragen (Versionsanzeige und FFmpeg-Hinweis)
let systemInfoPromise = null;
function systemInfo() {
  if (!systemInfoPromise) systemInfoPromise = api("GET", "/api/system");
  return systemInfoPromise;
}

async function checkSystem() {
  try {
    const sys = await systemInfo();
    const missing = [];
    if (!sys.ffprobe) missing.push("FFprobe");
    if (!sys.ffmpeg) missing.push("FFmpeg");
    if (missing.length) {
      const n = document.createElement("div");
      n.className = "notice";
      n.innerHTML = tHtml("nav.ffmpeg_missing_html", { tools: new Intl.ListFormat(LOCALE).format(missing) });
      $("main").prepend(n);
    }
  } catch (e) { /* Hinweis ist optional */ }
}

// Sortierung für Dashboard und „nächstes ungetaggtes Video“
function getSort() {
  return {
    sort: localStorage.getItem("vt-sort") || "path",
    dir: localStorage.getItem("vt-dir") || "asc",
  };
}
function setSort(sort, dir) {
  localStorage.setItem("vt-sort", sort);
  localStorage.setItem("vt-dir", dir);
}
