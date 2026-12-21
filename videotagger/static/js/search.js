"use strict";

let allTags = [];
let page = 1;
let activeSuggestion = 0;
let checkTimer = null;
let checkSeq = 0;

const OPERATORS = new Set(["UND", "ODER", "NICHT", "AND", "OR", "NOT"]);

// ---------------------------------------------------------------------------
// Zustand <-> URL
// ---------------------------------------------------------------------------
function readForm() {
  const [sort, dir] = $("#sort").value.split(":");
  return {
    q: $("#q").value.trim(),
    name: $("#name").value.trim(),
    status: $("#status").value,
    folder: $("#folder").value,
    missing: $("#missing").checked,
    rating: $("#rating").value,
    sort, dir,
  };
}

function writeUrl(state) {
  const p = new URLSearchParams();
  if (state.q) p.set("q", state.q);
  if (state.name) p.set("name", state.name);
  if (state.status !== "all") p.set("status", state.status);
  if (state.folder) p.set("folder", state.folder);
  if (state.missing) p.set("missing", "1");
  if (state.rating) p.set("rating", state.rating);
  if (state.sort !== "path" || state.dir !== "asc") p.set("sort", `${state.sort}:${state.dir}`);
  if (page > 1) p.set("page", page);
  const tab = location.hash === "#sql" ? "#sql" : "";
  history.replaceState(null, "", `/search.html${p.toString() ? "?" + p : ""}${tab}`);
}

function readUrl() {
  const p = new URLSearchParams(location.search);
  $("#q").value = p.get("q") || "";
  $("#name").value = p.get("name") || "";
  $("#status").value = p.get("status") || "all";
  $("#missing").checked = p.get("missing") === "1";
  $("#rating").value = p.get("rating") || "";
  $("#sort").value = p.get("sort") || "path:asc";
  if (!$("#sort").value) $("#sort").value = "path:asc";
  page = Math.max(1, Number(p.get("page")) || 1);
  return p.get("folder") || "";
}

// ---------------------------------------------------------------------------
// Ausdruck markieren
// ---------------------------------------------------------------------------
function renderPreview(q, check) {
  const box = $("#q-preview");
  $("#q").classList.toggle("invalid", !!(check && check.error));
  if (!q || !check) { box.innerHTML = ""; return; }
  const marks = [];
  if (check.error) marks.push({ start: check.error.start, end: Math.max(check.error.end, check.error.start + 1), cls: "err" });
  for (const u of check.unknown_tags) marks.push({ start: u.start, end: u.end, cls: "unknown" });
  marks.sort((a, b) => a.start - b.start);
  let html = "", pos = 0;
  const plain = text => esc(text).replace(/(^|[\s()])(UND|ODER|NICHT|AND|OR|NOT)(?=$|[\s()])/gi,
    (m, pre, op) => `${pre}<span class="op">${op}</span>`);
  for (const m of marks) {
    if (m.start < pos) continue;
    html += plain(q.slice(pos, m.start));
    const piece = q.slice(m.start, m.end) || " ";
    html += `<span class="${m.cls}">${esc(piece)}</span>`;
    pos = m.end;
  }
  html += plain(q.slice(pos));
  if (check.error) html += `<span class="msg">${esc(check.error.message)}</span>`;
  else if (check.unknown_tags.length) {
    const names = check.unknown_tags.map(u => `„${u.name}“`).join(", ");
    html += `<span class="msg">Unbekannte${check.unknown_tags.length > 1 ? " Tags" : "r Tag"}: ${esc(names)}</span>`;
  } else {
    html = "";
  }
  box.innerHTML = html;
}

async function checkQuery() {
  const q = $("#q").value;
  const seq = ++checkSeq;
  if (!q.trim()) { renderPreview("", null); return; }
  try {
    const r = await api("GET", `/api/search/check?q=${encodeURIComponent(q)}`);
    if (seq === checkSeq) renderPreview(q, r);
  } catch (e) { /* Markierung ist optional */ }
}

// ---------------------------------------------------------------------------
// Autovervollständigung für das Wort an der Cursorposition
// ---------------------------------------------------------------------------
function currentWord() {
  const input = $("#q");
  const text = input.value;
  const caret = input.selectionStart ?? text.length;
  // Innerhalb von Anführungszeichen?
  const before = text.slice(0, caret);
  const quotes = (before.match(/"/g) || []).length;
  if (quotes % 2 === 1) {
    const start = before.lastIndexOf('"');
    let end = text.indexOf('"', caret);
    end = end === -1 ? text.length : end + 1;
    return { start, end, word: text.slice(start + 1, caret), quoted: true };
  }
  let start = caret;
  while (start > 0 && !/[\s()"]/.test(text[start - 1])) start--;
  let end = caret;
  while (end < text.length && !/[\s()"]/.test(text[end])) end++;
  return { start, end, word: text.slice(start, caret), quoted: false };
}

function suggestions() {
  const { word, quoted } = currentWord();
  const key = word.trim().toLocaleLowerCase("de");
  if (!key || (!quoted && OPERATORS.has(word.toUpperCase()))) return [];
  return allTags
    .filter(t => t.name.toLocaleLowerCase("de").includes(key))
    .sort((a, b) => {
      const as = a.name.toLocaleLowerCase("de").startsWith(key) ? 0 : 1;
      const bs = b.name.toLocaleLowerCase("de").startsWith(key) ? 0 : 1;
      return as - bs || b.videos - a.videos || a.name.localeCompare(b.name, "de");
    })
    .slice(0, 10);
}

function renderSuggestions(show = true) {
  const box = $("#suggestions");
  const list = show ? suggestions() : [];
  if (!list.length) { box.classList.add("hidden"); box.innerHTML = ""; return; }
  activeSuggestion = Math.min(activeSuggestion, list.length - 1);
  box.innerHTML = list.map((t, i) =>
    `<div data-i="${i}" class="${i === activeSuggestion ? "active" : ""}">${esc(t.name)} <span class="muted small">(${t.videos})</span></div>`).join("");
  box.classList.remove("hidden");
}

function quoteName(name) {
  return /[\s]/.test(name) ? `"${name}"` : name;
}

function pick(tag) {
  const input = $("#q");
  const { start, end } = currentWord();
  const text = input.value;
  const insert = quoteName(tag.name) + " ";
  input.value = text.slice(0, start) + insert + text.slice(end).replace(/^\s+/, "");
  const caret = start + insert.length;
  input.setSelectionRange(caret, caret);
  renderSuggestions(false);
  scheduleCheck();
  input.focus();
}

function scheduleCheck() {
  clearTimeout(checkTimer);
  checkTimer = setTimeout(checkQuery, 200);
}

// ---------------------------------------------------------------------------
// Suche
// ---------------------------------------------------------------------------
async function runSearch() {
  const state = readForm();
  writeUrl(state);
  const p = new URLSearchParams({ q: state.q, name: state.name, status: state.status,
    sort: state.sort, dir: state.dir, page });
  if (state.folder) p.set("folder", state.folder);
  if (state.missing) p.set("missing", "true");
  if (state.rating) p.set("rating", state.rating);
  updateExportLinks(state);
  try {
    const r = await api("GET", `/api/search?${p}`);
    const pages = Math.max(1, Math.ceil(r.total / r.page_size));
    if (page > pages) { page = pages; return runSearch(); }
    $("#result-title").textContent = `${fmtNumber(r.total)} Treffer`;
    $("#results").innerHTML = r.items.length ? r.items.map(v => `
      <tr class="clickable" data-id="${v.id}">
        <td>${esc(v.filename)}
          ${v.status === "missing" ? '<span class="badge error">fehlend</span>' : ""}
          ${v.status === "error" ? '<span class="badge error">fehlerhaft</span>' : ""}</td>
        <td class="path muted small">${esc(dirOf(v.path))}</td>
        <td class="num">${fmtDuration(v.duration_s)}</td>
        <td class="rating-cell" title="${v.rating ? v.rating + " von 5" : "nicht bewertet"}">${v.rating ? "★".repeat(v.rating) : '<span class="muted">–</span>'}</td>
        <td><div class="tag-list">${v.tags.map(t => `<span class="chip" data-tag="${esc(t)}">${esc(t)}</span>`).join("")}</div></td>
        <td class="num"><button type="button" class="link danger" data-delete="${v.id}" data-name="${esc(v.filename)}"
          title="${v.status === "missing" ? "Aus der Datenbank entfernen" : "Aus der Datenbank entfernen, Datei in den Papierkorb"}">Löschen</button></td>
      </tr>`).join("")
      : `<tr><td colspan="6" class="empty">Keine Treffer.</td></tr>`;
    Bulk.decorate();
    $("#page-info").textContent = r.total ? `Seite ${page} von ${pages}` : "";
    $("#prev").disabled = page <= 1;
    $("#next").disabled = page >= pages;
    renderPreview(state.q, { error: null, unknown_tags: r.unknown_tags });
  } catch (e) {
    if (e.status === 400 && e.data.position) {
      renderPreview(state.q, { error: { message: e.message, ...e.data.position }, unknown_tags: [] });
      $("#result-title").textContent = "Ergebnisse";
      $("#results").innerHTML = `<tr><td colspan="6" class="empty">Bitte den Suchausdruck korrigieren.</td></tr>`;
      Bulk.decorate();
    } else showError(e);
  }
}

async function deleteVideo(id, name) {
  if (!(await confirmBox("Video löschen?",
    `„${name}“ wird aus der Datenbank entfernt (mit allen Tags und der Bewertung) und die Datei wird in den Papierkorb verschoben.`,
    "In den Papierkorb", true))) return;
  const r = await api("DELETE", `/api/videos/${id}`, { tab: "suche" });
  toast(r.trashed ? `„${name}“ liegt jetzt im Papierkorb.` : `„${name}“ wurde aus der Datenbank entfernt (Datei war nicht vorhanden).`);
  allTags = await api("GET", "/api/tags"); // Anzahl je Tag für die Autovervollständigung
  await runSearch();
}

function updateExportLinks(state) {
  // Export enthält immer alle Treffer, aber nie fehlende Videos
  const p = new URLSearchParams({ q: state.q, name: state.name, status: state.status, sort: state.sort, dir: state.dir });
  if (state.folder) p.set("folder", state.folder);
  if (state.rating) p.set("rating", state.rating);
  $("#export-m3u").href = `/api/export/search.m3u?${p}`;
  $("#export-csv").href = `/api/export/search.csv?${p}`;
}

async function downloadPost(url, body) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    let msg = `Fehler ${res.status}`;
    try { msg = (await res.json()).error || msg; } catch { /* ignorieren */ }
    throw new Error(msg);
  }
  const disposition = res.headers.get("Content-Disposition") || "";
  const name = (disposition.match(/filename="([^"]+)"/) || [])[1] || "export";
  const blob = await res.blob();
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  return Number(res.headers.get("X-Export-Count") || 0);
}

function dirOf(path) {
  const i = Math.max(path.lastIndexOf("/"), path.lastIndexOf("\\"));
  return path.slice(0, i);
}

// ---------------------------------------------------------------------------
// SQL-Konsole
// ---------------------------------------------------------------------------
const EXAMPLES = [
  ["Längste Videos", "SELECT filename, round(duration_s / 60, 1) AS minuten, path\nFROM videos\nWHERE status = 'ok'\nORDER BY duration_s DESC\nLIMIT 20"],
  ["Tags nach Häufigkeit", "SELECT t.name, COUNT(*) AS videos\nFROM tags t JOIN video_tags vt ON vt.tag_id = t.id\nGROUP BY t.id\nORDER BY videos DESC"],
  ["Videos nach Codec", "SELECT video_codec, audio_codec, COUNT(*) AS anzahl\nFROM videos\nGROUP BY video_codec, audio_codec\nORDER BY anzahl DESC"],
  ["Größe je Ordner (GB)", "SELECT f.path, COUNT(v.id) AS videos, round(SUM(v.size_bytes) / 1e9, 1) AS gb\nFROM folders f LEFT JOIN videos v ON v.folder_id = f.id\nGROUP BY f.id"],
  ["Videos mit nur einem Tag", "SELECT v.id, v.filename, t.name AS tag\nFROM videos v\nJOIN video_tags vt ON vt.video_id = v.id\nJOIN tags t ON t.id = vt.tag_id\nGROUP BY v.id\nHAVING COUNT(*) = 1"],
  ["Beste Bewertungen", "SELECT id, filename, rating\nFROM videos\nWHERE rating IS NOT NULL\nORDER BY rating DESC, filename"],
  ["Videos mit Tag-Beschreibung 'ABC'", "SELECT DISTINCT v.id, v.filename, t.name AS tag, t.description\nFROM videos v\nJOIN video_tags vt ON vt.video_id = v.id\nJOIN tags t ON t.id = vt.tag_id\nWHERE t.description LIKE '%ABC%'\nORDER BY v.filename"],
  ["Alle Tags mit Beschreibung", "SELECT id, name, description\nFROM tags\nORDER BY name"],
  ["HD-Videos ohne Tags", "SELECT id, filename, width, height\nFROM videos v\nWHERE height >= 720\n  AND NOT EXISTS (SELECT 1 FROM video_tags vt WHERE vt.video_id = v.id)"],
];

async function runSql() {
  const query = $("#sql").value;
  if (!query.trim()) return;
  $("#run-sql").disabled = true;
  $("#sql-info").textContent = "Abfrage läuft…";
  try {
    const r = await api("POST", "/api/sql", { query });
    const table = $("#sql-result");
    $("#sql-export").classList.toggle("hidden", !r.columns.some(c => c.toLowerCase() === "id"));
    if (!r.columns.length) {
      table.innerHTML = "";
      $("#sql-info").textContent = `Abfrage ausgeführt (${r.elapsed_ms} ms), keine Spalten.`;
      return;
    }
    table.innerHTML = `<thead><tr>${r.columns.map(c => `<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>` +
      r.rows.map(row => `<tr>${row.map(v => v === null
        ? '<td class="null">NULL</td>'
        : `<td title="${esc(v)}">${esc(v)}</td>`).join("")}</tr>`).join("") + "</tbody>";
    $("#sql-info").textContent = `${fmtNumber(r.row_count)} Zeile${r.row_count === 1 ? "" : "n"} in ${r.elapsed_ms} ms` +
      (r.truncated ? " · Ausgabe auf 1.000 Zeilen begrenzt" : "");
  } catch (e) {
    $("#sql-result").innerHTML = "";
    $("#sql-export").classList.add("hidden");
    $("#sql-info").textContent = e.message;
  } finally {
    $("#run-sql").disabled = false;
  }
}

async function loadSchema() {
  const tables = await api("GET", "/api/sql/schema");
  $("#schema").innerHTML = tables.map(t => `
    <details ${["videos", "tags", "video_tags"].includes(t.name) ? "open" : ""}>
      <summary><code style="display:inline;padding:0" data-insert="${esc(t.name)}">${esc(t.name)}</code></summary>
      ${t.columns.map(c => `<code data-insert="${esc(c.name)}">${esc(c.name)} <span class="muted">${esc(c.type)}${c.pk ? " · PK" : ""}</span></code>`).join("")}
    </details>`).join("");
}

function insertAtCursor(el, text) {
  const s = el.selectionStart, e = el.selectionEnd;
  el.value = el.value.slice(0, s) + text + el.value.slice(e);
  el.setSelectionRange(s + text.length, s + text.length);
  el.focus();
}

// ---------------------------------------------------------------------------
// Tabs und Ereignisse
// ---------------------------------------------------------------------------
function showTab(name) {
  document.querySelectorAll(".tab").forEach(b => b.classList.toggle("active", b.dataset.tab === name));
  $("#tab-tags").classList.toggle("hidden", name !== "tags");
  $("#tab-sql").classList.toggle("hidden", name !== "sql");
  history.replaceState(null, "", location.pathname + location.search + (name === "sql" ? "#sql" : ""));
  if (name === "sql" && !$("#schema").innerHTML) loadSchema().catch(showError);
}

document.querySelectorAll(".tab").forEach(b => b.addEventListener("click", () => showTab(b.dataset.tab)));

const q = $("#q");
q.addEventListener("input", () => { activeSuggestion = 0; renderSuggestions(); scheduleCheck(); });
q.addEventListener("click", () => renderSuggestions());
q.addEventListener("blur", () => setTimeout(() => renderSuggestions(false), 150));
q.addEventListener("keydown", e => {
  const list = $("#suggestions").classList.contains("hidden") ? [] : suggestions();
  if (e.key === "ArrowDown" && list.length) { e.preventDefault(); activeSuggestion = Math.min(list.length - 1, activeSuggestion + 1); renderSuggestions(); }
  else if (e.key === "ArrowUp" && list.length) { e.preventDefault(); activeSuggestion = Math.max(0, activeSuggestion - 1); renderSuggestions(); }
  else if ((e.key === "Tab" || e.key === "Enter") && list.length) { e.preventDefault(); pick(list[activeSuggestion]); }
  else if (e.key === "Escape") renderSuggestions(false);
});
$("#suggestions").addEventListener("mousedown", e => {
  const div = e.target.closest("div[data-i]");
  if (!div) return;
  e.preventDefault();
  pick(suggestions()[Number(div.dataset.i)]);
});

$("#search-form").addEventListener("submit", e => { e.preventDefault(); page = 1; runSearch(); });
["#status", "#folder", "#rating", "#sort", "#missing"].forEach(sel =>
  $(sel).addEventListener("change", () => { page = 1; runSearch(); }));
$("#prev").addEventListener("click", () => { page--; runSearch(); });
$("#next").addEventListener("click", () => { page++; runSearch(); });
$("#results").addEventListener("click", e => {
  if (e.target.closest(".sel")) return; // Checkbox der Mehrfachauswahl
  const del = e.target.closest("button[data-delete]");
  if (del) { deleteVideo(Number(del.dataset.delete), del.dataset.name).catch(showError); return; }
  const chip = e.target.closest(".chip[data-tag]");
  if (chip) {
    // Klick auf einen Tag ergänzt den Ausdruck um „UND Tag“
    const cur = $("#q").value.trim();
    const name = quoteName(chip.dataset.tag);
    $("#q").value = cur ? `${cur.includes(" ODER ") || cur.includes(" OR ") ? `(${cur})` : cur} UND ${name}` : name;
    page = 1;
    runSearch();
    return;
  }
  const tr = e.target.closest("tr[data-id]");
  if (tr) location.href = `/player.html?id=${tr.dataset.id}`;
});

$("#run-sql").addEventListener("click", runSql);
$("#sql-export").addEventListener("click", async e => {
  const btn = e.target.closest("button[data-format]");
  if (!btn) return;
  try {
    const n = await downloadPost("/api/export/sql", { query: $("#sql").value, format: btn.dataset.format });
    toast(`${fmtNumber(n)} Videos exportiert`);
  } catch (err) { showError(err); }
});
$("#sql").addEventListener("keydown", e => {
  if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); runSql(); }
});
$("#examples").innerHTML += EXAMPLES.map(([label], i) => `<option value="${i}">${esc(label)}</option>`).join("");
$("#examples").addEventListener("change", e => {
  if (e.target.value === "") return;
  $("#sql").value = EXAMPLES[Number(e.target.value)][1];
  e.target.value = "";
  runSql();
});
$("#schema").addEventListener("click", e => {
  const code = e.target.closest("code[data-insert]");
  if (code) { e.preventDefault(); insertAtCursor($("#sql"), code.dataset.insert); }
});

async function init() {
  renderNav("search");
  Bulk.init({ table: "#results", onDone: async () => { allTags = await api("GET", "/api/tags"); runSearch(); } });
  const folderParam = readUrl();
  try {
    const [tags, folders] = await Promise.all([api("GET", "/api/tags"), api("GET", "/api/folders")]);
    allTags = tags;
    $("#folder").innerHTML += folders.map(f => `<option value="${f.id}">${esc(f.path)}${f.enabled ? "" : " (deaktiviert)"}</option>`).join("");
    $("#folder").value = folderParam;
  } catch (e) { showError(e); }
  if (location.hash === "#sql") showTab("sql");
  runSearch();
}

init();
