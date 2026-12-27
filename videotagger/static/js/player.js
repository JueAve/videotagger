"use strict";

const params = new URLSearchParams(location.search);
let videoId = Number(params.get("id"));
const video = $("#video");
const seek = $("#seek");

// Eine ID pro Browser-Tab, damit der Server höchstens einen FFmpeg-Prozess je Tab startet
let tabId = sessionStorage.getItem("vt-tab");
if (!tabId) {
  tabId = (crypto.randomUUID ? crypto.randomUUID() : String(Math.random()).slice(2));
  sessionStorage.setItem("vt-tab", tabId);
}

let info = null;       // Videodaten vom Server
let duration = 0;      // Gesamtlaufzeit aus der Datenbank (FFprobe)
let offset = 0;        // Startzeit des aktuellen Streams (Remux/Transkodierung)
let seeking = false;   // Benutzer zieht den Fortschrittsbalken
let allTags = [];      // alle Tags für die Autovervollständigung
let assigned = [];     // Tags des Videos (noch nicht gespeichert)
let savedIds = "";     // zuletzt gespeicherter Zustand
let activeSuggestion = -1;
let autoMuted = false;  // nur für Autoplay stummgeschaltet, nicht vom Benutzer

// ---------------------------------------------------------------------------
// Player
// ---------------------------------------------------------------------------
const isDirect = () => info && info.delivery === "direct";

function streamUrl(t) {
  const q = new URLSearchParams({ tab: tabId });
  if (!isDirect() && t > 0) q.set("t", t.toFixed(2));
  return `/api/videos/${videoId}/stream?${q}`;
}

function currentTime() {
  return isDirect() ? video.currentTime : offset + video.currentTime;
}

function showMessage(text) {
  const el = $("#video-msg");
  el.textContent = text || "";
  el.classList.toggle("hidden", !text);
}

// Datei gerade nicht erreichbar (z. B. Tresor gesperrt, Laufwerk nicht eingebunden)
function showUnavailable(v) {
  const el = $("#video-msg");
  el.innerHTML = `<div><strong>${te("player.unavailable")}</strong></div>
    <div class="small" style="margin:6px 0; word-break:break-all">${esc(v.path)}</div>
    <div class="small">${te("player.unavailable_hint")}</div>
    <button id="btn-retry" style="margin-top:10px">${te("player.retry")}</button>`;
  el.classList.remove("hidden");
  $("#btn-retry").addEventListener("click", () => loadVideo(videoId));
}

function seekTo(t, keepPlaying = !video.paused) {
  if (!info) return;
  const max = duration || video.duration || 0;
  t = Math.max(0, max ? Math.min(t, max - 0.5) : t);
  if (isDirect()) {
    video.currentTime = t;
  } else {
    // Stream mit Startzeit neu laden (-ss)
    offset = t;
    video.src = streamUrl(t);
    if (keepPlaying) video.play().catch(() => {});
  }
  updateTime();
}

function updateTime() {
  const t = currentTime();
  if (!seeking) seek.value = t;
  $("#t-cur").textContent = fmtDuration(seeking ? Number(seek.value) : t);
}

function togglePlay() {
  if (video.paused) video.play().catch(err => showMessage(t("player.play_failed", { message: err.message })));
  else video.pause();
}

function toggleFullscreen() {
  const wrap = $("#wrap");
  if (document.fullscreenElement) document.exitFullscreen();
  else wrap.requestFullscreen().catch(() => {});
}

function updateVolumeUi() {
  $("#btn-mute").textContent = video.muted || video.volume === 0 ? "🔇" : "🔊";
  $("#volume").value = video.muted ? 0 : video.volume;
}

video.addEventListener("play", () => { $("#btn-play").textContent = "⏸"; showMessage(""); });
video.addEventListener("pause", () => { $("#btn-play").textContent = "▶"; });
video.addEventListener("timeupdate", updateTime);
video.addEventListener("loadedmetadata", () => {
  if (!duration && isFinite(video.duration)) {
    duration = video.duration;
    seek.max = duration;
    $("#t-total").textContent = fmtDuration(duration);
  }
});
video.addEventListener("waiting", () => {});
video.addEventListener("error", () => {
  if (!video.src) return;
  const code = video.error ? video.error.code : 0;
  const reason = t({ 2: "player.reason_network", 3: "player.reason_decode", 4: "player.reason_format" }[code] || "player.reason_unknown");
  showMessage(t("player.cannot_play_reason", { reason }));
  explainStreamError(video.src);
});

function deliveryName(mode) {
  return t({ direct: "player.delivery_direct", remux: "player.delivery_remux", transcode: "player.delivery_transcode" }[mode]);
}

// Hat der Server statt des Videos einen Fehler geschickt, dessen Meldung anzeigen
async function explainStreamError(src) {
  try {
    const r = await fetch(src, { headers: { Range: "bytes=0-1" } });
    let detail = "";
    if (!r.ok) {
      const body = await r.text();
      try { detail = JSON.parse(body).error || ""; } catch { detail = body.slice(0, 200); }
      detail = detail || t("player.server_status", { status: r.status });
    } else {
      const buf = new Uint8Array(await r.arrayBuffer());
      if (!buf.length) detail = t("player.no_data");
      else detail = t("player.format_unsupported",
        { type: r.headers.get("Content-Type") || "?", delivery: info ? deliveryName(info.delivery) : "?" });
    }
    if (video.src === src) showMessage(t("player.cannot_play_detail", { detail }));
  } catch (e) { /* Meldung von oben bleibt stehen */ }
}
video.addEventListener("click", togglePlay);
video.addEventListener("dblclick", toggleFullscreen);

$("#btn-play").addEventListener("click", togglePlay);
$("#btn-back").addEventListener("click", () => seekTo(currentTime() - 10));
$("#btn-fwd").addEventListener("click", () => seekTo(currentTime() + 10));
$("#btn-full").addEventListener("click", toggleFullscreen);
$("#btn-mute").addEventListener("click", () => {
  if (autoMuted) { unmuteAfterAutoplay(); return; }
  video.muted = !video.muted;
  if (!video.muted && video.volume === 0) video.volume = 0.5;
  localStorage.setItem("vt-muted", video.muted ? "1" : "0");
  updateVolumeUi();
});
$("#volume").addEventListener("input", e => {
  autoMuted = false;
  $("#unmute").classList.add("hidden");
  video.volume = Number(e.target.value);
  video.muted = video.volume === 0;
  localStorage.setItem("vt-volume", video.volume);
  localStorage.setItem("vt-muted", video.muted ? "1" : "0");
  updateVolumeUi();
});
seek.addEventListener("input", () => { seeking = true; updateTime(); });
seek.addEventListener("change", () => { seeking = false; seekTo(Number(seek.value)); });

// Beim Verlassen der Seite den FFmpeg-Prozess dieses Tabs beenden
window.addEventListener("pagehide", () => {
  if (info && !isDirect()) {
    fetch("/api/streams/stop", {
      method: "POST", keepalive: true,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tab: tabId }),
    }).catch(() => {});
  }
});

// ---------------------------------------------------------------------------
// Tags
// ---------------------------------------------------------------------------
function idsKey(list) { return list.map(t => t.id).sort((a, b) => a - b).join(","); }
function isDirty() { return idsKey(assigned) !== savedIds; }

const byName = (a, b) => a.name.localeCompare(b.name, LOCALE, { sensitivity: "base" }) || a.name.localeCompare(b.name, LOCALE);

function renderRecent() {
  const taken = new Set(assigned.map(t => t.id));
  // Zuerst die zuletzt verwendeten, dann mit den am häufigsten verwendeten auffüllen
  const MAX_QUICK_TAGS = 24;
  const recent = recentIds().map(id => allTags.find(t => t.id === id)).filter(t => t && !taken.has(t.id));
  const shown = new Set(recent.map(t => t.id));
  const frequent = allTags
    .filter(t => !taken.has(t.id) && !shown.has(t.id) && t.videos > 0)
    .sort((a, b) => b.videos - a.videos || a.name.localeCompare(b.name, LOCALE));
  // Reihenfolge wie ausgewählt: zuletzt verwendete vorne
  const list = [...recent, ...frequent].slice(0, MAX_QUICK_TAGS);
  $("#recent").classList.toggle("hidden", !list.length);
  $("#recent-chips").innerHTML = list.map(t => `<span class="chip" data-id="${t.id}">+ ${esc(t.name)}</span>`).join("");
}

$("#recent-chips").addEventListener("click", e => {
  const chip = e.target.closest(".chip[data-id]");
  if (!chip) return;
  const tag = allTags.find(t => t.id === Number(chip.dataset.id));
  if (tag && !assigned.some(t => t.id === tag.id)) assigned.push(tag);
  renderChips();
});

function renderChips() {
  const box = $("#chips");
  box.innerHTML = assigned.length
    ? [...assigned].sort(byName).map(tag => `<span class="chip">${esc(tag.name)}<button data-id="${tag.id}" title="${te("player.remove_tag")}">×</button></span>`).join("")
    : `<span class="muted small">${te("player.no_tags")}</span>`;
  $("#dirty").textContent = isDirty() ? t("player.unsaved") : "\u00a0";
  renderRecent();
}

$("#chips").addEventListener("click", e => {
  const btn = e.target.closest("button[data-id]");
  if (!btn) return;
  assigned = assigned.filter(t => t.id !== Number(btn.dataset.id));
  // Eingabefeld nicht fokussieren: das würde die Vorschlagsliste öffnen
  renderChips();
});

function currentSuggestions() {
  const q = $("#tag-input").value.trim();
  const key = q.toLocaleLowerCase(LOCALE);
  const taken = new Set(assigned.map(t => t.id));
  let list = allTags.filter(t => !taken.has(t.id));
  if (key) {
    list = list.filter(t => t.name.toLocaleLowerCase(LOCALE).includes(key));
    list.sort((a, b) => {
      const as = a.name.toLocaleLowerCase(LOCALE).startsWith(key) ? 0 : 1;
      const bs = b.name.toLocaleLowerCase(LOCALE).startsWith(key) ? 0 : 1;
      return as - bs || b.videos - a.videos || a.name.localeCompare(b.name, LOCALE);
    });
  } else {
    list.sort((a, b) => b.videos - a.videos || a.name.localeCompare(b.name, LOCALE));
  }
  const items = list.slice(0, 12).map(t => ({ type: "tag", tag: t, label: t.name }));
  const exact = allTags.some(t => t.name.toLocaleLowerCase(LOCALE) === key);
  if (q && !exact) items.push({ type: "create", label: t("player.create_tag_suggestion", { name: q }), name: q });
  return items;
}

function renderSuggestions(show = true) {
  const box = $("#suggestions");
  const items = currentSuggestions();
  if (!show || !items.length) { box.classList.add("hidden"); box.innerHTML = ""; return items; }
  if (activeSuggestion >= items.length) activeSuggestion = items.length - 1;
  box.innerHTML = items.map((it, i) =>
    `<div data-i="${i}" class="${it.type === "create" ? "create" : ""} ${i === activeSuggestion ? "active" : ""}">` +
    `${esc(it.label)}${it.type === "tag" ? ` <span class="muted small">(${it.tag.videos})</span>` : ""}</div>`).join("");
  box.classList.remove("hidden");
  return items;
}

async function pick(item) {
  if (!item) return;
  if (item.type === "tag") {
    assigned.push(item.tag);
  } else {
    const ok = await confirmBox(t("player.create_tag_title"), t("player.create_tag_text", { name: item.name }), t("common.create"));
    if (!ok) return;
    try {
      const tag = await api("POST", "/api/tags", { name: item.name });
      tag.videos = 0;
      allTags.push(tag);
      assigned.push(tag);
    } catch (e) {
      if (e.status === 409 && e.data.tag) {
        const existing = allTags.find(t => t.id === e.data.tag.id) || e.data.tag;
        if (!assigned.some(t => t.id === existing.id)) assigned.push(existing);
      } else { showError(e); return; }
    }
  }
  $("#tag-input").value = "";
  activeSuggestion = -1;
  renderChips();
  renderSuggestions(false);
  $("#tag-input").focus();
}

const input = $("#tag-input");
input.addEventListener("input", () => { activeSuggestion = input.value.trim() ? 0 : -1; renderSuggestions(); });
input.addEventListener("focus", () => renderSuggestions());
input.addEventListener("blur", () => setTimeout(() => renderSuggestions(false), 150));
input.addEventListener("keydown", e => {
  if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) return; // global behandelt
  const items = currentSuggestions();
  if (e.key === "ArrowDown") { e.preventDefault(); activeSuggestion = Math.min(items.length - 1, activeSuggestion + 1); renderSuggestions(); }
  else if (e.key === "ArrowUp") { e.preventDefault(); activeSuggestion = Math.max(0, activeSuggestion - 1); renderSuggestions(); }
  else if (e.key === "Enter") {
    e.preventDefault();
    if (!input.value.trim()) return;
    pick(items[Math.max(0, activeSuggestion)]);
  } else if (e.key === "Escape") { input.value = ""; renderSuggestions(false); input.blur(); }
  else if (e.key === "Backspace" && !input.value && assigned.length) { assigned.pop(); renderChips(); }
});
$("#suggestions").addEventListener("mousedown", e => {
  const div = e.target.closest("div[data-i]");
  if (!div) return;
  e.preventDefault();
  pick(currentSuggestions()[Number(div.dataset.i)]);
});

async function save() {
  // Neu hinzugefügte Tags zählen als zuletzt verwendet, der zuletzt hinzugefügte ganz vorne
  const before = new Set(savedIds.split(",").filter(Boolean).map(Number));
  const added = assigned.filter(t => !before.has(t.id)).map(t => t.id).reverse();
  const result = await api("PUT", `/api/videos/${videoId}/tags`, { tag_ids: assigned.map(t => t.id) });
  assigned = result;
  savedIds = idsKey(assigned);
  rememberRecent(usageOrder(assigned, added));
  renderChips();
}

async function nextId() {
  // Nächstes Video aus dem Schnellfilter des Dashboards (in der Datenbank gespeichert)
  const { sort, dir } = getSort();
  return (await api("GET", `/api/videos/dashboard/next?after=${videoId}&sort=${sort}&dir=${dir}`)).id;
}

async function goNext(known) {
  const r = { id: known === undefined ? await nextId() : known };
  // Nächstes Video ohne Neuladen der Seite öffnen: so darf der Browser es direkt mit Ton abspielen
  if (r.id) await loadVideo(r.id, true);
  else { toast(t("player.no_more_videos")); setTimeout(() => { location.href = "/"; }, 1200); }
}

$("#btn-save").addEventListener("click", () => save().then(() => toast(t("common.saved"))).catch(showError));
$("#btn-save-next").addEventListener("click", saveAndNext);
$("#btn-skip").addEventListener("click", async () => {
  if (isDirty() && !(await confirmDiscard())) return;
  goNext().catch(showError);
});

function confirmDiscard() {
  return confirmBox(t("player.discard_title"), t("player.discard_text"), t("player.discard"), true);
}

// Vor/Zurück durch alle Videos (getaggt oder nicht) in der Sortierung des Dashboards
let neighbors = { prev: null, next: null };
async function loadNeighbors(id) {
  neighbors = { prev: null, next: null };
  $("#btn-prev").disabled = $("#btn-next").disabled = true;
  const { sort, dir } = getSort();
  const n = await api("GET", `/api/videos/${id}/neighbors?sort=${sort}&dir=${dir}`);
  if (id !== videoId) return;
  neighbors = n;
  $("#btn-prev").disabled = !n.prev;
  $("#btn-next").disabled = !n.next;
}
async function step(which) {
  const target = neighbors[which];
  if (!target) return;
  if (isDirty() && !(await confirmDiscard())) return;
  await loadVideo(target, true);
}
$("#btn-prev").addEventListener("click", () => step("prev").catch(showError));
$("#btn-next").addEventListener("click", () => step("next").catch(showError));

async function deleteVideo() {
  if (!info) return;
  const id = videoId;
  const name = info.filename;
  // Bei jedem Löschen frisch abfragen: Die Wahl kann in einem anderen Tab oder durch einen Neustart geändert sein
  const permanent = (await api("GET", "/api/settings")).delete_permanently === true;
  if (!info || id !== videoId || document.querySelector("dialog[open]")) return;
  if (!(await confirmBox(t("player.delete_confirm_title"),
    t(permanent ? "player.delete_confirm_permanent_text" : "player.delete_confirm_text", { name }),
    t(permanent ? "player.delete_confirm_permanent_ok" : "player.delete_confirm_ok"), true))) return;
  // Nachfolger vorher bestimmen: nach dem Löschen fehlt die Position in der Sortierung
  const next = await nextId();
  // Wiedergabe beenden, damit die Datei nicht mehr geöffnet ist (wichtig unter Windows)
  video.pause();
  video.removeAttribute("src");
  video.load();
  try {
    const r = await api("DELETE", `/api/videos/${id}`, { tab: tabId, permanent });
    toast(t(r.deleted ? "player.deleted_permanently" : r.trashed ? "player.deleted_trashed" : "player.deleted_no_file", { name }));
    info = null;
    assigned = [];
    savedIds = "";
    await goNext(next);
  } catch (e) {
    showError(e);
    loadVideo(id); // Datei ist noch da: wieder abspielen
  }
}
$("#btn-delete").addEventListener("click", () => deleteVideo().catch(showError));

async function saveAndNext() {
  try {
    if (!assigned.length && !(await confirmBox(t("player.untagged_title"),
      t("player.untagged_text"), t("common.next")))) return;
    await save();
    await goNext();
  } catch (e) { showError(e); }
}

window.addEventListener("beforeunload", e => {
  if (isDirty()) { e.preventDefault(); e.returnValue = ""; }
});

// ---------------------------------------------------------------------------
// Bewertung (wird sofort gespeichert, erneuter Klick auf denselben Stern löscht sie)
// ---------------------------------------------------------------------------
function renderStars(rating, hover = 0) {
  const box = $("#stars");
  if (!box.children.length) {
    box.innerHTML = [1, 2, 3, 4, 5].map(n =>
      `<button class="star" data-n="${n}" role="radio">★</button>`).join("");
  }
  for (const b of box.children) {
    const n = Number(b.dataset.n);
    b.classList.toggle("on", n <= (hover || rating || 0));
    b.classList.toggle("hover", !!hover);
    b.setAttribute("aria-checked", String(n === rating));
    b.title = t(n === rating ? "player.stars_clear" : "player.stars", { count: n });
  }
}

$("#stars").addEventListener("mouseover", e => {
  const b = e.target.closest("button[data-n]");
  if (b) renderStars(info.rating, Number(b.dataset.n));
});
$("#stars").addEventListener("mouseleave", () => renderStars(info.rating));
$("#stars").addEventListener("click", async e => {
  const b = e.target.closest("button[data-n]");
  if (!b || !info) return;
  const n = Number(b.dataset.n);
  const rating = info.rating === n ? null : n;
  try {
    const r = await api("PUT", `/api/videos/${videoId}/rating`, { rating });
    info.rating = r.rating;
    renderStars(info.rating);
    toast(r.rating ? t("player.rated", { rating: r.rating }) : t("player.rating_removed"));
  } catch (err) { showError(err); }
});

// ---------------------------------------------------------------------------
// Schnitteditor: Bereiche markieren und ohne Neukodierung herausschneiden
// ---------------------------------------------------------------------------
let cutIn = null;      // Anfang des markierten Bereichs (Sekunden)
let cutOut = null;     // Ende des markierten Bereichs
let cutRanges = [];    // zu entfernende Bereiche [[Start, Ende], …], sortiert und ohne Überlappung
let cutBusy = false;

const cutLength = () => duration || (isFinite(video.duration) ? video.duration : 0);
const cutPct = t => `${Math.max(0, Math.min(100, cutLength() ? t / cutLength() * 100 : 0))}%`;

// Zeit mit Zehntelsekunden, z. B. 1:05,3 (Dezimalzeichen je nach Sprache)
const DECIMAL = new Intl.NumberFormat(LOCALE).formatToParts(0.5).find(p => p.type === "decimal").value;
function fmtCutTime(sec) {
  return `${fmtDuration(sec)}${DECIMAL}${Math.floor((sec % 1) * 10)}`;
}

function mergeRanges(list) {
  const sorted = list.map(r => [...r]).sort((a, b) => a[0] - b[0]);
  const out = [];
  for (const r of sorted) {
    if (out.length && r[0] <= out[out.length - 1][1]) out[out.length - 1][1] = Math.max(out[out.length - 1][1], r[1]);
    else out.push(r);
  }
  return out;
}

function cutSelection() {
  if (cutIn === null && cutOut === null) return null;
  let s = cutIn ?? 0, e = cutOut ?? cutLength();
  if (s > e) [s, e] = [e, s];
  return e - s >= 0.1 ? [s, e] : null;
}

function resetCut() {
  cutIn = cutOut = null;
  cutRanges = [];
  renderCut();
}

function updateCutPos() {
  $("#cut-pos").style.left = cutPct(currentTime());
}

function renderCut() {
  const bar = $("#cut-bar");
  bar.querySelectorAll(".cut-removed").forEach(el => el.remove());
  for (const [s, e] of cutRanges) {
    const el = document.createElement("div");
    el.className = "cut-removed";
    el.style.left = cutPct(s);
    el.style.width = `calc(${cutPct(e)} - ${cutPct(s)})`;
    bar.insertBefore(el, $("#cut-sel"));
  }
  const sel = (cutIn !== null || cutOut !== null) ? [cutIn ?? 0, cutOut ?? cutLength()].sort((a, b) => a - b) : null;
  $("#cut-sel").classList.toggle("hidden", !sel);
  if (sel) {
    $("#cut-sel").style.left = cutPct(sel[0]);
    $("#cut-sel").style.width = `calc(${cutPct(sel[1])} - ${cutPct(sel[0])})`;
  }
  $("#cut-in-t").textContent = cutIn === null ? "" : fmtCutTime(cutIn);
  $("#cut-out-t").textContent = cutOut === null ? "" : fmtCutTime(cutOut);
  $("#cut-list").innerHTML = cutRanges.map(([s, e], i) =>
    `<li>✂ ${fmtCutTime(s)} – ${fmtCutTime(e)}<button data-i="${i}" title="${te("cut.keep_range")}">×</button></li>`).join("");
  const removed = cutRanges.reduce((sum, [s, e]) => sum + e - s, 0);
  $("#cut-summary").textContent = cutRanges.length
    ? t("cut.summary", { count: cutRanges.length, duration: fmtDuration(removed) })
    : "";
  $("#cut-save").disabled = cutBusy || !cutRanges.length;
  updateCutPos();
}

function setCutIn() {
  if (!info) return;
  cutIn = currentTime();
  if (cutOut !== null && cutOut <= cutIn) cutOut = null;
  $("#cut").open = true;
  renderCut();
}

function setCutOut() {
  if (!info) return;
  cutOut = currentTime();
  if (cutIn !== null && cutIn >= cutOut) cutIn = null;
  $("#cut").open = true;
  renderCut();
}

function removeSelection() {
  const sel = cutSelection();
  if (!sel) { toast(t("cut.select_first"), true); return; }
  cutRanges = mergeRanges([...cutRanges, sel]);
  cutIn = cutOut = null;
  $("#cut").open = true;
  renderCut();
}

function keepSelection() {
  const sel = cutSelection();
  if (!sel) { toast(t("cut.select_first"), true); return; }
  const extra = [];
  if (sel[0] > 0.05) extra.push([0, sel[0]]);
  if (cutLength() - sel[1] > 0.05) extra.push([sel[1], cutLength()]);
  cutRanges = mergeRanges([...cutRanges, ...extra]);
  cutIn = cutOut = null;
  renderCut();
}

async function saveCut() {
  if (!info || cutBusy || !cutRanges.length) return;
  const removed = cutRanges.reduce((sum, [s, e]) => sum + e - s, 0);
  const backup = $("#cut-backup").checked;
  const trash = !backup && $("#cut-trash").checked;
  const text = [
    t("cut.confirm_text", { count: cutRanges.length, name: info.filename, duration: fmtDuration(removed) }),
    t(backup ? "cut.confirm_backup" : trash ? "cut.confirm_trash" : "cut.confirm_delete"),
    isDirty() ? t("cut.confirm_unsaved") : "",
  ].filter(Boolean).join(" ");
  if (!(await confirmBox(t("cut.confirm_title"), text, t("cut.confirm_ok"), !backup))) return;
  if (isDirty()) await save();
  const id = videoId;
  cutBusy = true;
  $("#cut-save").textContent = t("cut.running");
  renderCut();
  // Wiedergabe beenden, damit die Datei nicht mehr geöffnet ist (wichtig unter Windows)
  video.pause();
  video.removeAttribute("src");
  video.load();
  showMessage(t("cut.running_message"));
  try {
    const r = await api("POST", `/api/videos/${id}/cut`, { remove: cutRanges, backup, trash, tab: tabId });
    toast(t(r.backup ? "cut.done_backup" : r.trashed ? "cut.done_trash" : "cut.done_deleted",
      { duration: fmtDuration(r.duration_after), file: r.backup ? r.backup.split(/[\\/]/).pop() : "" }));
  } catch (e) {
    showError(e);
  } finally {
    cutBusy = false;
    $("#cut-save").textContent = t("cut.save");
  }
  if (id === videoId) await loadVideo(id);
}

$("#cut-in").addEventListener("click", setCutIn);
$("#cut-out").addEventListener("click", setCutOut);
$("#cut-remove").addEventListener("click", removeSelection);
$("#cut-keep").addEventListener("click", keepSelection);
$("#cut-reset").addEventListener("click", resetCut);
$("#cut-save").addEventListener("click", () => saveCut().catch(showError));
$("#cut-list").addEventListener("click", e => {
  const btn = e.target.closest("button[data-i]");
  if (!btn) return;
  cutRanges.splice(Number(btn.dataset.i), 1);
  renderCut();
});
$("#cut-bar").addEventListener("click", e => {
  const rect = e.currentTarget.getBoundingClientRect();
  if (cutLength()) seekTo((e.clientX - rect.left) / rect.width * cutLength());
});
video.addEventListener("timeupdate", updateCutPos);
// Sicherheitskopie und Papierkorb: Wahl wird in der Datenbank gespeichert
function updateCutTrash() {
  // Mit Sicherheitskopie spielt der Papierkorb keine Rolle
  $("#cut-trash").disabled = $("#cut-backup").checked;
}
for (const [sel, key] of [["#cut-backup", "cut_backup"], ["#cut-trash", "cut_trash"]]) {
  $(sel).addEventListener("change", async e => {
    updateCutTrash();
    try { await api("PUT", "/api/settings", { [key]: e.target.checked }); }
    catch (err) { e.target.checked = !e.target.checked; updateCutTrash(); showError(err); }
  });
}
api("GET", "/api/settings").then(s => {
  $("#cut-backup").checked = !!s.cut_backup;
  $("#cut-trash").checked = s.cut_trash !== false;
  updateCutTrash();
}).catch(() => {});
// Auf- oder zugeklappt bleibt im Browser gespeichert
$("#cut").open = localStorage.getItem("vt-cut-open") === "1";
$("#cut").addEventListener("toggle", () => localStorage.setItem("vt-cut-open", $("#cut").open ? "1" : "0"));

// ---------------------------------------------------------------------------
// Tastenkürzel
// ---------------------------------------------------------------------------
document.addEventListener("keydown", e => {
  if (document.querySelector("dialog[open]")) return;
  if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); saveAndNext(); return; }
  const tag = (e.target.tagName || "").toLowerCase();
  if (tag === "input" && e.target.type === "text" || tag === "textarea" || tag === "select") return;
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  switch (e.key) {
    case " ": e.preventDefault(); togglePlay(); break;
    case "ArrowLeft": e.preventDefault(); seekTo(currentTime() - 10); break;
    case "ArrowRight": e.preventDefault(); seekTo(currentTime() + 10); break;
    case "f": case "F": e.preventDefault(); toggleFullscreen(); break;
    case "m": case "M": e.preventDefault(); $("#btn-mute").click(); break;
    case "Home": e.preventDefault(); seekTo(0); break;
    case "Delete": e.preventDefault(); deleteVideo().catch(showError); break;
    case "PageUp": e.preventDefault(); step("prev").catch(showError); break;
    case "PageDown": e.preventDefault(); step("next").catch(showError); break;
    case "?": e.preventDefault(); showShortcuts(); break;
    case "t": case "T": e.preventDefault(); $("#tag-input").focus(); break;
    case "i": case "I": e.preventDefault(); setCutIn(); break;
    case "o": case "O": e.preventDefault(); setCutOut(); break;
    case "x": case "X": e.preventDefault(); removeSelection(); break;
    default:
      if (/^[0-9]$/.test(e.key) && duration) { e.preventDefault(); seekTo(duration * Number(e.key) / 10); }
  }
});

function showShortcuts() {
  const rows = [
    [t("shortcuts.key_space"), t("shortcuts.play")],
    ["← / →", t("shortcuts.skip")],
    ["0 … 9", t("shortcuts.percent")],
    [t("shortcuts.key_home"), t("shortcuts.start")],
    ["F", t("shortcuts.fullscreen")],
    ["M", t("shortcuts.mute")],
    ["T", t("shortcuts.focus_tag")],
    [t("shortcuts.key_page"), t("shortcuts.prev_next")],
    ["I / O", t("shortcuts.cut_range")],
    ["X", t("shortcuts.cut_remove")],
    [t("shortcuts.key_delete"), t("shortcuts.delete")],
    [t("shortcuts.key_enter_tag"), t("shortcuts.accept_tag")],
    [t("shortcuts.key_backspace_tag"), t("shortcuts.remove_last_tag")],
    [t("shortcuts.key_ctrl_enter"), t("shortcuts.save_next")],
  ];
  const dlg = document.createElement("dialog");
  dlg.innerHTML = `<h3>${te("shortcuts.heading")}</h3><table class="shortcuts">${rows.map(([k, v]) =>
    `<tr><td><span class="kbd">${esc(k)}</span></td><td>${esc(v)}</td></tr>`).join("")}</table>
    <div class="buttons"><button class="primary">${te("common.close")}</button></div>`;
  dlg.querySelector("button").addEventListener("click", () => dlg.close());
  dlg.addEventListener("close", () => dlg.remove());
  document.body.appendChild(dlg);
  dlg.showModal();
}

// ---------------------------------------------------------------------------
// Laden
// ---------------------------------------------------------------------------
function renderMeta(v) {
  const rows = [
    [t("common.path"), v.path],
    [t("common.duration"), fmtDuration(v.duration_s)],
    [t("player.meta_size"), fmtSize(v.size_bytes)],
    [t("player.meta_resolution"), v.width && v.height ? `${v.width} × ${v.height}` : "–"],
    [t("player.meta_container"), v.container || "–"],
    [t("player.meta_codecs"), [v.video_codec, v.audio_codec].filter(Boolean).join(" / ") || "–"],
    [t("player.meta_delivery"), deliveryName(v.delivery)],
    [t("player.meta_created"), fmtDate(v.file_created_at)],
    [t("player.meta_changed"), fmtDate(v.file_last_change_at)],
    [t("player.meta_imported"), fmtDate(v.imported_at)],
  ];
  $("#meta").innerHTML = rows.map(([k, val]) => `<dt>${esc(k)}</dt><dd>${esc(val)}</dd>`).join("");
}

// ---------------------------------------------------------------------------
// Automatische Wiedergabe
// ---------------------------------------------------------------------------

async function autoplay() {
  try {
    await video.play();
  } catch (err) {
    if (err.name !== "NotAllowedError") return;
    // Browser blockiert Autoplay mit Ton: stumm starten und Hinweis anzeigen
    if (!video.muted) {
      video.muted = true;
      autoMuted = true;
      updateVolumeUi();
      try { await video.play(); } catch { return; }
      $("#unmute").classList.remove("hidden");
    }
  }
}

function unmuteAfterAutoplay() {
  if (!autoMuted) return;
  autoMuted = false;
  video.muted = false;
  updateVolumeUi();
  $("#unmute").classList.add("hidden");
}

$("#unmute").addEventListener("click", e => { e.stopPropagation(); unmuteAfterAutoplay(); });
// Jede Bedienung der Seite erlaubt danach Ton: dann automatisch wieder einschalten
document.addEventListener("pointerdown", e => {
  if (!e.target.closest("#btn-mute, #volume")) unmuteAfterAutoplay();
}, { capture: true });
document.addEventListener("keydown", e => { if (!["Tab", "Shift", "Control", "Alt", "Meta"].includes(e.key)) unmuteAfterAutoplay(); }, { capture: true });

// ---------------------------------------------------------------------------
// Video laden
// ---------------------------------------------------------------------------
async function loadVideo(id, push = false) {
  videoId = Number(id);
  if (push) history.pushState({ id: videoId }, "", `/player.html?id=${videoId}`);
  info = null;
  offset = 0;
  showMessage("");
  video.removeAttribute("src");
  video.load();
  seek.value = 0;
  $("#t-cur").textContent = "0:00";
  $("#tag-input").value = "";
  resetCut();
  if (!videoId) { showMessage(t("player.no_video")); return; }
  loadNeighbors(videoId).catch(() => {});
  try {
    const [v, tags] = await Promise.all([api("GET", `/api/videos/${videoId}`), api("GET", "/api/tags")]);
    if (v.id !== videoId) return; // inzwischen anderes Video gewählt
    info = v;
    allTags = tags;
    assigned = v.tags.map(t => allTags.find(a => a.id === t.id) || t);
    savedIds = idsKey(assigned);
    document.title = t("player.page_title_video", { name: v.filename });
    $("#title").textContent = v.filename;
    $("#title-folder").textContent = v.path.slice(0, Math.max(v.path.lastIndexOf("/"), v.path.lastIndexOf("\\")));
    renderMeta(v);
    renderStars(v.rating);
    renderChips();
    duration = v.duration_s || 0;
    seek.max = duration || 0;
    $("#t-total").textContent = fmtDuration(duration || null);
    if (v.status === "missing") showMessage(t("player.file_missing"));
    else if (v.status === "error") showMessage(t("player.file_error"));
    else if (!v.available) showUnavailable(v);
    else {
      video.src = streamUrl(0);
      autoplay();
    }
  } catch (e) {
    showError(e);
    showMessage(e.message);
  }
}

window.addEventListener("popstate", e => {
  const id = (e.state && e.state.id) || Number(new URLSearchParams(location.search).get("id"));
  loadVideo(id);
});

// ---------------------------------------------------------------------------
// Videogröße per Ziehen ändern (wird gespeichert)
// ---------------------------------------------------------------------------
const SIZE_KEY = "vt-video-width";
const layout = $(".player-layout");
const MIN_VIDEO = 320, MIN_ASIDE = 280;

function applyVideoWidth(w) {
  if (!w) {
    layout.classList.remove("custom");
    layout.style.gridTemplateColumns = "";
    return;
  }
  const max = layout.clientWidth - MIN_ASIDE - 20;
  w = Math.round(Math.max(MIN_VIDEO, Math.min(w, max)));
  layout.classList.add("custom");
  layout.style.gridTemplateColumns = `${w}px 12px minmax(${MIN_ASIDE}px, 1fr)`;
  return w;
}

(() => {
  const splitter = $("#splitter");
  let dragging = false;
  splitter.addEventListener("pointerdown", e => {
    dragging = true;
    splitter.setPointerCapture(e.pointerId);
    splitter.classList.add("dragging");
    document.body.classList.add("resizing");
    e.preventDefault();
  });
  splitter.addEventListener("pointermove", e => {
    if (!dragging) return;
    applyVideoWidth(e.clientX - layout.getBoundingClientRect().left);
  });
  const stop = () => {
    if (!dragging) return;
    dragging = false;
    splitter.classList.remove("dragging");
    document.body.classList.remove("resizing");
    const w = layout.querySelector("section").getBoundingClientRect().width;
    localStorage.setItem(SIZE_KEY, String(Math.round(w)));
  };
  splitter.addEventListener("pointerup", stop);
  splitter.addEventListener("pointercancel", stop);
  splitter.addEventListener("dblclick", () => {
    localStorage.removeItem(SIZE_KEY);
    applyVideoWidth(0);
  });
  window.addEventListener("resize", () => applyVideoWidth(Number(localStorage.getItem(SIZE_KEY)) || 0));
})();

function init() {
  applyVideoWidth(Number(localStorage.getItem(SIZE_KEY)) || 0);
  renderNav("");
  checkSystem();
  const vol = localStorage.getItem("vt-volume");
  if (vol !== null) video.volume = Number(vol);
  video.muted = localStorage.getItem("vt-muted") === "1";
  updateVolumeUi();
  history.replaceState({ id: videoId }, "", location.href);
  loadVideo(videoId);
}

init();
