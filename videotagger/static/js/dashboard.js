"use strict";

let page = 1;
let totalPages = 1;
// Schnellfilter, wird in der Datenbank gespeichert (Einstellung „dashboard_filter“).
// Haken an = mit Tag bzw. Bewertung, Haken aus = ohne.
let filter = { tagged: false, rated: false };
// Speichern des Filters läuft noch: „Taggen starten“ wartet darauf, weil der Server ihn liest
let filterSaved = Promise.resolve();

async function loadStats() {
  const s = await api("GET", "/api/stats");
  $("#st-total").textContent = fmtNumber(s.total);
  $("#st-untagged").textContent = fmtNumber(s.untagged);
  $("#st-tagged").textContent = fmtNumber(s.tagged);
  const pct = s.total ? Math.round(s.tagged / s.total * 100) : 0;
  $("#st-percent").textContent = s.total ? `${pct} %` : "";
  $("#st-meter").style.width = `${pct}%`;
  const notice = $("#missing-notice");
  notice.classList.toggle("hidden", !s.missing);
  if (s.missing) {
    notice.innerHTML = tHtml("dashboard.missing_html", { count: s.missing });
  }
  $("#no-folders").classList.toggle("hidden", s.folders > 0);
}

async function loadList() {
  const { sort, dir } = getSort();
  $("#sort").value = `${sort}:${dir}`;
  const p = new URLSearchParams({ sort, dir, page });
  for (const [k, v] of Object.entries(filter)) p.set(k, v);
  const data = await api("GET", `/api/videos/dashboard?${p}`);
  $("#list-title").textContent = listTitle();
  totalPages = Math.max(1, Math.ceil(data.total / data.page_size));
  if (page > totalPages) { page = totalPages; return loadList(); }
  const tbody = $("#list");
  if (!data.items.length) {
    tbody.innerHTML = `<tr><td colspan="7" class="empty">${data.total === 0 ? te("dashboard.empty") : ""}</td></tr>`;
  } else {
    tbody.innerHTML = data.items.map(v => `
      <tr class="clickable" data-id="${v.id}">
        <td class="name">${esc(v.filename)} ${v.status === "error" ? `<span class="badge error">${te("common.badge_error")}</span>` : ""}</td>
        <td class="path muted small">${esc(relativeDir(v.path, v.folder))}</td>
        <td class="tags small">${v.tags ? esc(v.tags) : '<span class="muted">–</span>'}</td>
        <td class="rating-cell" title="${v.rating ? te("common.rating_of_5", { rating: v.rating }) : te("common.not_rated")}">${v.rating ? "★".repeat(v.rating) : '<span class="muted">–</span>'}</td>
        <td class="num">${fmtDuration(v.duration_s)}</td>
        ${v.file_created_at || !v.file_last_change_at ? `<td class="date">${fmtDate(v.file_created_at)}</td>`
          : `<td class="date muted" title="${te("common.created_fallback_title")}">${fmtDate(v.file_last_change_at)}</td>`}
        <td class="date">${fmtDate(v.imported_at)}</td>
      </tr>`).join("");
  }
  bulk.decorate();
  $("#page-info").textContent = data.total
    ? t("common.page_videos", { page, pages: totalPages, videos: t("common.videos", { count: data.total }) }) : "";
  // „Taggen starten“ öffnet das erste Video aus dem Schnellfilter
  $("#start-tagging").disabled = data.total === 0;
  $("#prev").disabled = page <= 1;
  $("#next").disabled = page >= totalPages;
}

function listTitle() {
  return t(`dashboard.list_${filter.tagged ? "tagged" : "untagged"}_${filter.rated ? "rated" : "unrated"}`);
}

function showFilter() {
  document.querySelectorAll("#quick-filter input[data-filter]").forEach(box => {
    box.checked = !!filter[box.dataset.filter];
  });
}

async function loadFilter() {
  try {
    const s = await api("GET", "/api/settings");
    if (s.dashboard_filter) filter = { ...filter, ...s.dashboard_filter };
  } catch (e) { showError(e); }
  showFilter();
}

function relativeDir(path, folder) {
  // Ordner relativ zum Stammverzeichnis anzeigen, z. B. „/mnt/videos › Serien/Staffel 1“
  const sepIdx = Math.max(path.lastIndexOf("/"), path.lastIndexOf("\\"));
  const dir = path.slice(0, sepIdx);
  if (folder && dir.toLowerCase().startsWith(folder.toLowerCase())) {
    const rest = dir.slice(folder.length).replace(/^[\\/]/, "");
    return rest ? `${folder} › ${rest}` : folder;
  }
  return dir;
}

async function refresh() {
  try { await Promise.all([loadStats(), loadList()]); } catch (e) { showError(e); }
}

$("#list").addEventListener("click", e => {
  if (e.target.closest(".sel")) return; // Checkbox der Mehrfachauswahl
  const tr = e.target.closest("tr[data-id]");
  if (tr) location.href = `/player.html?id=${tr.dataset.id}`;
});
$("#sort").addEventListener("change", e => {
  const [sort, dir] = e.target.value.split(":");
  setSort(sort, dir);
  page = 1;
  loadList().catch(showError);
});
document.querySelectorAll("th.sortable").forEach(th => th.addEventListener("click", () => {
  const cur = getSort();
  const sort = th.dataset.sort;
  const dir = cur.sort === sort ? (cur.dir === "asc" ? "desc" : "asc") : (["imported", "created"].includes(sort) ? "desc" : "asc");
  setSort(sort, dir);
  page = 1;
  loadList().catch(showError);
}));
$("#quick-filter").addEventListener("change", async e => {
  const box = e.target.closest("input[data-filter]");
  if (!box) return;
  filter[box.dataset.filter] = box.checked;
  page = 1;
  loadList().catch(showError);
  filterSaved = api("PUT", "/api/settings", { dashboard_filter: { [box.dataset.filter]: box.checked } })
    .catch(showError);
  await filterSaved;
});
$("#start-tagging").addEventListener("click", async () => {
  try {
    await filterSaved;
    const { sort, dir } = getSort();
    const r = await api("GET", `/api/videos/dashboard/next?sort=${sort}&dir=${dir}`);
    if (r.id) location.href = `/player.html?id=${r.id}`;
  } catch (e) { showError(e); }
});
$("#prev").addEventListener("click", () => { page--; loadList().catch(showError); });
$("#next").addEventListener("click", () => { page++; loadList().catch(showError); });

renderNav("index");
const bulk = Bulk.init({ table: "#list", onDone: refresh });
checkSystem();
Scan.init(refresh);
loadFilter().then(refresh);
