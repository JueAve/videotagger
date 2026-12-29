"use strict";

let allTags = [];
let page = 1;
let activeSuggestion = 0;
let checkTimer = null;
let checkSeq = 0;
let searchBulk = null;   // Mehrfachauswahl in den Suchtreffern
let sqlBulk = null;      // Mehrfachauswahl im Ergebnis der SQL-Konsole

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
    const names = check.unknown_tags.map(u => t("common.quoted", { text: u.name })).join(", ");
    html += `<span class="msg">${te("search.unknown_tags", { count: check.unknown_tags.length, tags: names })}</span>`;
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
  const key = word.trim().toLocaleLowerCase(LOCALE);
  if (!key || (!quoted && OPERATORS.has(word.toUpperCase()))) return [];
  return allTags
    .filter(t => t.name.toLocaleLowerCase(LOCALE).includes(key))
    .sort((a, b) => {
      const as = a.name.toLocaleLowerCase(LOCALE).startsWith(key) ? 0 : 1;
      const bs = b.name.toLocaleLowerCase(LOCALE).startsWith(key) ? 0 : 1;
      return as - bs || b.videos - a.videos || a.name.localeCompare(b.name, LOCALE);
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
    $("#result-title").textContent = t("search.hits", { count: r.total });
    $("#results").innerHTML = r.items.length ? r.items.map(v => `
      <tr class="clickable" data-id="${v.id}">
        <td class="name">${esc(v.filename)}
          ${v.status === "missing" ? `<span class="badge error">${te("common.badge_missing")}</span>` : ""}
          ${v.status === "error" ? `<span class="badge error">${te("common.badge_error")}</span>` : ""}</td>
        <td class="path muted small">${esc(dirOf(v.path))}</td>
        <td class="num">${fmtDuration(v.duration_s)}</td>
        <td class="rating-cell" title="${v.rating ? te("common.rating_of_5", { rating: v.rating }) : te("common.not_rated")}">${v.rating ? "★".repeat(v.rating) : '<span class="muted">–</span>'}</td>
        <td><div class="tag-list">${v.tags.map(name => `<span class="chip" data-tag="${esc(name)}">${esc(name)}</span>`).join("")}</div></td>
        <td class="num"><button type="button" class="link danger" data-delete="${v.id}" data-name="${esc(v.filename)}"
          title="${te("search.delete_title")}">${te("common.delete")}</button></td>
      </tr>`).join("")
      : `<tr><td colspan="6" class="empty">${te("search.no_hits")}</td></tr>`;
    searchBulk.decorate();
    $("#page-info").textContent = r.total ? t("common.page", { page, pages }) : "";
    $("#prev").disabled = page <= 1;
    $("#next").disabled = page >= pages;
    renderPreview(state.q, { error: null, unknown_tags: r.unknown_tags });
  } catch (e) {
    if (e.status === 400 && e.data.position) {
      renderPreview(state.q, { error: { message: e.message, ...e.data.position }, unknown_tags: [] });
      $("#result-title").textContent = t("search.results");
      $("#results").innerHTML = `<tr><td colspan="6" class="empty">${te("search.fix_query")}</td></tr>`;
      searchBulk.decorate();
    } else showError(e);
  }
}

async function deleteVideo(id, name) {
  if (!(await confirmBox(t("search.delete_confirm_title"),
    t("search.delete_confirm_text", { name }), t("search.delete_confirm_ok"), true))) return;
  await api("DELETE", `/api/videos/${id}`, { tab: "suche", keep_file: true });
  toast(t("search.deleted", { name }));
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
    let msg = t("common.error_status", { status: res.status });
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
  [t("sql.example_longest"), "SELECT filename, round(duration_s / 60, 1) AS duration_min, path\nFROM videos\nWHERE status = 'ok'\nORDER BY duration_s DESC\nLIMIT 20"],
  [t("sql.example_tags"), "SELECT t.name, COUNT(*) AS videos\nFROM tags t JOIN video_tags vt ON vt.tag_id = t.id\nGROUP BY t.id\nORDER BY videos DESC"],
  [t("sql.example_codecs"), "SELECT video_codec, audio_codec, COUNT(*) AS videos\nFROM videos\nGROUP BY video_codec, audio_codec\nORDER BY videos DESC"],
  [t("sql.example_folder_size"), "SELECT f.path, COUNT(v.id) AS videos, round(SUM(v.size_bytes) / 1e9, 1) AS gb\nFROM folders f LEFT JOIN videos v ON v.folder_id = f.id\nGROUP BY f.id"],
  [t("sql.example_single_tag"), "SELECT v.id, v.filename, t.name AS tag\nFROM videos v\nJOIN video_tags vt ON vt.video_id = v.id\nJOIN tags t ON t.id = vt.tag_id\nGROUP BY v.id\nHAVING COUNT(*) = 1"],
  [t("sql.example_only_tag"), "SELECT *\nFROM v_onlytag\nWHERE tag = 'ABC'\nORDER BY filename"],
  [t("sql.example_best"), "SELECT id, filename, rating\nFROM videos\nWHERE rating IS NOT NULL\nORDER BY rating DESC, filename"],
  [t("sql.example_description"), "SELECT DISTINCT v.id, v.filename, t.name AS tag, t.description\nFROM videos v\nJOIN video_tags vt ON vt.video_id = v.id\nJOIN tags t ON t.id = vt.tag_id\nWHERE t.description LIKE '%ABC%'\nORDER BY v.filename"],
  [t("sql.example_all_tags"), "SELECT id, name, description\nFROM tags\nORDER BY name"],
  [t("sql.example_hd"), "SELECT id, filename, width, height\nFROM videos v\nWHERE height >= 720\n  AND NOT EXISTS (SELECT 1 FROM video_tags vt WHERE vt.video_id = v.id)"],
];

let savedQueries = [];
let lastOkQuery = null;  // zuletzt erfolgreich ausgeführt, nur das lässt sich speichern
let loadedName = "";     // Name der geladenen Abfrage, Vorschlag beim erneuten Speichern

function updateSaveButton() {
  const ok = lastOkQuery !== null && $("#sql").value.trim() === lastOkQuery;
  $("#save-sql").disabled = !ok;
  $("#save-sql").title = ok ? t("sql.save_title") : t("sql.save_disabled_title");
}

async function loadSavedQueries() {
  savedQueries = await api("GET", "/api/sql/saved");
  $("#saved-sql").classList.toggle("hidden", !savedQueries.length);
  $("#saved-chips").innerHTML = savedQueries.map(s =>
    `<span class="chip"><button type="button" class="load" data-load="${s.id}" title="${esc(s.query)}">${esc(s.name)}</button>` +
    `<button type="button" data-delete="${s.id}" title="${te("sql.delete_title")}">×</button></span>`).join("");
}

async function saveSql() {
  const query = lastOkQuery;
  const name = ((await promptBox(t("sql.save_heading"), loadedName, t("sql.save_text"), t("common.save"))) || "").trim();
  if (!name) return;
  try {
    await api("POST", "/api/sql/saved", { name, query });
  } catch (e) {
    if (e.data?.code !== "sql_errors.name_exists") throw e;
    if (!(await confirmBox(t("sql.overwrite_heading"), t("sql.overwrite_text", { name }), t("sql.overwrite_ok")))) return;
    await api("POST", "/api/sql/saved", { name, query, overwrite: true });
  }
  loadedName = name;
  toast(t("sql.query_saved", { name }));
  await loadSavedQueries();
}

async function deleteSavedQuery(saved) {
  if (!(await confirmBox(t("sql.delete_heading"), t("sql.delete_text", { name: saved.name }), t("common.delete"), true))) return;
  await api("DELETE", `/api/sql/saved/${saved.id}`);
  if (loadedName === saved.name) loadedName = "";
  toast(t("sql.query_deleted", { name: saved.name }));
  await loadSavedQueries();
}

// Bis SQL_ALL Zeilen steht das ganze Ergebnis in der Tabelle. Darüber stehen nur die Zeilen rund um den
// sichtbaren Ausschnitt im DOM, Platzhalter darüber und darunter halten die Höhe der Bildlaufleiste.
const SQL_ALL = 1000;
const SQL_MARGIN = 100;  // zusätzliche Zeilen ober- und unterhalb des Ausschnitts
let sqlRows = [];
let sqlIds = null;       // Video-ID je Zeile (null = keine), oder null, wenn das Ergebnis keine Videos enthält
let sqlRowHeight = 0;
let sqlRange = [0, 0];   // gezeichnete Zeilen [von, bis)

const sqlRowHtml = (row, i) => `<tr${sqlIds && sqlIds[i] !== null ? ` data-id="${sqlIds[i]}" data-row="${i}"` : ""}>${row.map(v => v === null
  ? '<td class="null">NULL</td>'
  : `<td title="${esc(v)}">${esc(v)}</td>`).join("")}</tr>`;

function clearSqlResult() {
  sqlRows = [];
  sqlIds = null;
  updateSqlExport();
  $("#sql-result").innerHTML = "";
  sqlBulk.clear();
}

function showSqlResult(r, scroll) {
  const table = $("#sql-result");
  sqlRows = r.rows;
  sqlIds = r.video_ids;
  updateSqlExport();
  table.innerHTML = `<thead><tr>${r.columns.map(c => `<th>${esc(c)}</th>`).join("")}</tr></thead>` +
    `<tbody>${sqlRows.slice(0, SQL_ALL).map(sqlRowHtml).join("")}</tbody>`;
  sqlBulk.clear();
  if (sqlIds) sqlBulk.decorate();
  if (sqlRows.length > SQL_ALL) {
    sqlRowHeight = table.tBodies[0].getBoundingClientRect().height / SQL_ALL;
    table.parentElement.scrollTop = 0;
    drawSqlRows(true);
  }
  table.parentElement.scrollTop = scroll.top;
  table.parentElement.scrollLeft = scroll.left;
}

// CSV gibt es zu jedem Ergebnis, die Playlist nur, wenn Videos darin sind
const hasSqlVideos = () => !!sqlIds && sqlIds.some(id => id !== null);

function updateSqlExport() {
  $("#sql-export").classList.toggle("hidden", !sqlRows.length);
  const videos = hasSqlVideos();
  const m3u = $("#sql-export [data-format=m3u]");
  m3u.disabled = !videos;
  m3u.title = t(videos ? "search.export_m3u_title" : "sql.export_m3u_disabled_title");
  $("#sql-export [data-format=csv]").title = t(videos ? "search.export_csv_title" : "sql.export_table_title");
}

function drawSqlRows(force = false) {
  if (sqlRows.length <= SQL_ALL) return;
  const table = $("#sql-result");
  const box = table.parentElement;
  const total = sqlRows.length;
  const first = Math.min(total - 1, Math.floor(box.scrollTop / sqlRowHeight));
  const last = Math.min(total, first + Math.ceil(box.clientHeight / sqlRowHeight) + 1);
  if (!force && first >= sqlRange[0] && last <= sqlRange[1]) return;
  // Spalten nie schmaler werden lassen, sonst springen sie beim Scrollen
  for (const th of table.tHead.rows[0].cells) th.style.minWidth = `${th.getBoundingClientRect().width}px`;
  const from = Math.max(0, first - SQL_MARGIN);
  const to = Math.min(total, last + SQL_MARGIN);
  const spacer = n => n ? `<tbody class="spacer"><tr><td colspan="${sqlRows[0].length}" style="height:${n * sqlRowHeight}px"></td></tr></tbody>` : "";
  for (const body of [...table.tBodies]) body.remove();
  table.insertAdjacentHTML("beforeend",
    `${spacer(from)}<tbody>${sqlRows.slice(from, to).map((row, i) => sqlRowHtml(row, from + i)).join("")}</tbody>${spacer(total - to)}`);
  sqlRange = [from, to];
  if (sqlIds) sqlBulk.decorate();
}

// scroll: Bildlaufposition, die nach dem Taggen erhalten bleibt; eine neue Abfrage beginnt oben links
async function runSql(query = $("#sql").value, scroll = { top: 0, left: 0 }) {
  if (!query.trim()) return;
  $("#run-sql").disabled = true;
  $("#sql-info").textContent = t("sql.running");
  try {
    const r = await api("POST", "/api/sql", { query });
    lastOkQuery = query.trim();
    if (!r.columns.length) {
      clearSqlResult();
      $("#sql-info").textContent = t("sql.no_columns", { ms: r.elapsed_ms });
      return;
    }
    showSqlResult(r, scroll);
    $("#sql-info").textContent = t("sql.result", { count: r.row_count, ms: r.elapsed_ms }) +
      (r.row_count && !r.video_ids ? ` · ${t("sql.no_select")}` : "");
  } catch (e) {
    lastOkQuery = null;
    clearSqlResult();
    $("#sql-info").textContent = e.message;
  } finally {
    $("#run-sql").disabled = false;
    updateSaveButton();
  }
}

async function loadSchema() {
  const tables = await api("GET", "/api/sql/schema");
  $("#schema").innerHTML = tables.map(table => `
    <details ${["videos", "tags", "video_tags"].includes(table.name) ? "open" : ""}>
      <summary><code style="display:inline;padding:0" data-insert="${esc(table.name)}">${esc(table.name)}</code></summary>
      ${table.columns.map(c => `<code data-insert="${esc(c.name)}">${esc(c.name)} <span class="muted">${esc(c.type)}${c.pk ? " · PK" : ""}</span></code>`).join("")}
    </details>`).join("");
}

function insertAtCursor(el, text) {
  const s = el.selectionStart, e = el.selectionEnd;
  el.value = el.value.slice(0, s) + text + el.value.slice(e);
  el.setSelectionRange(s + text.length, s + text.length);
  el.focus();
  el.dispatchEvent(new Event("input"));
}

// ---------------------------------------------------------------------------
// Tabs und Ereignisse
// ---------------------------------------------------------------------------
function showTab(name) {
  document.querySelectorAll(".tab").forEach(b => b.classList.toggle("active", b.dataset.tab === name));
  $("#tab-tags").classList.toggle("hidden", name !== "tags");
  $("#tab-sql").classList.toggle("hidden", name !== "sql");
  (name === "sql" ? sqlBulk : searchBulk).activate();
  history.replaceState(null, "", location.pathname + location.search + (name === "sql" ? "#sql" : ""));
  if (name === "sql" && !$("#schema").innerHTML) {
    loadSchema().catch(showError);
    loadSavedQueries().catch(showError);
  }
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
// Beim Blättern oben in der neuen Seite beginnen, sonst bleibt die Ansicht am Ende von bis zu 5000 Zeilen stehen
async function turnPage(step) {
  page += step;
  await runSearch();
  $("#result-title").scrollIntoView({ block: "center" });
}
$("#prev").addEventListener("click", () => turnPage(-1));
$("#next").addEventListener("click", () => turnPage(1));
$("#results").addEventListener("click", e => {
  if (e.target.closest(".sel")) return; // Checkbox der Mehrfachauswahl
  const del = e.target.closest("button[data-delete]");
  if (del) { deleteVideo(Number(del.dataset.delete), del.dataset.name).catch(showError); return; }
  const chip = e.target.closest(".chip[data-tag]");
  if (chip) {
    // Klick auf einen Tag ergänzt den Ausdruck um „UND Tag“, der Operator in der gewählten Sprache
    const cur = $("#q").value.trim();
    const name = quoteName(chip.dataset.tag);
    $("#q").value = cur ? `${/\s(ODER|OR)\s/i.test(cur) ? `(${cur})` : cur} ${t("search.operator_and")} ${name}` : name;
    page = 1;
    runSearch();
    return;
  }
  const tr = e.target.closest("tr[data-id]");
  if (tr) location.href = `/player.html?id=${tr.dataset.id}`;
});

$("#run-sql").addEventListener("click", () => runSql());
$("#sql-result").parentElement.addEventListener("scroll", () => drawSqlRows());
window.addEventListener("resize", () => drawSqlRows());
$("#save-sql").addEventListener("click", () => saveSql().catch(showError));
$("#sql").addEventListener("input", updateSaveButton);
updateSaveButton();
$("#saved-chips").addEventListener("click", e => {
  const btn = e.target.closest("button");
  if (!btn) return;
  const saved = savedQueries.find(s => s.id === Number(btn.dataset.load || btn.dataset.delete));
  if (!saved) return;
  if (btn.dataset.delete) { deleteSavedQuery(saved).catch(showError); return; }
  $("#sql").value = saved.query;
  loadedName = saved.name;
  runSql();
});
$("#sql-export").addEventListener("click", async e => {
  const btn = e.target.closest("button[data-format]");
  if (!btn) return;
  try {
    // Wie beim Taggen zählt die angezeigte Abfrage, nicht ein inzwischen geänderter Text im Eingabefeld
    const key = hasSqlVideos() ? "sql.exported" : "sql.exported_rows";
    const n = await downloadPost("/api/export/sql", { query: lastOkQuery, format: btn.dataset.format });
    toast(t(key, { count: n }));
  } catch (err) { showError(err); }
});
$("#sql").addEventListener("keydown", e => {
  if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); runSql(); }
});
$("#examples").innerHTML += EXAMPLES.map(([label], i) => `<option value="${i}">${esc(label)}</option>`).join("");
$("#examples").addEventListener("change", e => {
  if (e.target.value === "") return;
  $("#sql").value = EXAMPLES[Number(e.target.value)][1];
  loadedName = "";
  e.target.value = "";
  runSql();
});
$("#schema").addEventListener("click", e => {
  const code = e.target.closest("code[data-insert]");
  if (code) { e.preventDefault(); insertAtCursor($("#sql"), code.dataset.insert); }
});

async function reloadAfterTagging() {
  try {
    allTags = await api("GET", "/api/tags");
    await runSearch();
  } catch (e) { showError(e); }
}

async function init() {
  renderNav("search");
  searchBulk = Bulk.init({ table: "#results", onDone: reloadAfterTagging });
  sqlBulk = Bulk.init({
    table: "#sql-result",
    ids: () => sqlIds || [],
    // Die angezeigte Abfrage erneut ausführen, auch wenn im Eingabefeld inzwischen etwas anderes steht
    onDone: () => {
      const box = $("#sql-result").parentElement;
      runSql(lastOkQuery, { top: box.scrollTop, left: box.scrollLeft });
      reloadAfterTagging();
    },
  });
  const folderParam = readUrl();
  try {
    const [tags, folders] = await Promise.all([api("GET", "/api/tags"), api("GET", "/api/folders")]);
    allTags = tags;
    $("#folder").innerHTML += folders.filter(f => f.enabled).map(f => `<option value="${f.id}">${esc(f.path)}</option>`).join("");
    $("#folder").value = folderParam;
    if ($("#folder").selectedIndex < 0) $("#folder").value = "";  // Ordner aus der Adresse ist nicht mehr aktiv
  } catch (e) { showError(e); }
  if (location.hash === "#sql") showTab("sql");
  runSearch();
}

init();
