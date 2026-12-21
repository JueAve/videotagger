"use strict";

let page = 1;
let totalPages = 1;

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
    notice.innerHTML = `${fmtNumber(s.missing)} Video${s.missing === 1 ? "" : "s"} wurde${s.missing === 1 ? "" : "n"}
      beim letzten Scan nicht gefunden. <a href="/settings.html#missing">Liste der fehlenden Videos</a>`;
  }
  $("#no-folders").classList.toggle("hidden", s.folders > 0);
}

async function loadList() {
  const { sort, dir } = getSort();
  $("#sort").value = `${sort}:${dir}`;
  const data = await api("GET", `/api/videos/untagged?sort=${sort}&dir=${dir}&page=${page}`);
  totalPages = Math.max(1, Math.ceil(data.total / data.page_size));
  if (page > totalPages) { page = totalPages; return loadList(); }
  const tbody = $("#list");
  if (!data.items.length) {
    tbody.innerHTML = `<tr><td colspan="4" class="empty">${data.total === 0 ? "Keine ungetaggten Videos. 🎉" : ""}</td></tr>`;
  } else {
    tbody.innerHTML = data.items.map(v => `
      <tr class="clickable" data-id="${v.id}">
        <td class="name">${esc(v.filename)} ${v.status === "error" ? '<span class="badge error">fehlerhaft</span>' : ""}</td>
        <td class="path muted small">${esc(relativeDir(v.path, v.folder))}</td>
        <td class="num">${fmtDuration(v.duration_s)}</td>
        <td class="date">${fmtDate(v.imported_at)}</td>
      </tr>`).join("");
  }
  Bulk.decorate();
  $("#page-info").textContent = data.total
    ? `Seite ${page} von ${totalPages} · ${fmtNumber(data.total)} Videos` : "";
  $("#start-tagging").disabled = data.total === 0;
  $("#prev").disabled = page <= 1;
  $("#next").disabled = page >= totalPages;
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
  const dir = cur.sort === sort ? (cur.dir === "asc" ? "desc" : "asc") : (sort === "imported" ? "desc" : "asc");
  setSort(sort, dir);
  page = 1;
  loadList().catch(showError);
}));
$("#start-tagging").addEventListener("click", async () => {
  try {
    const { sort, dir } = getSort();
    const r = await api("GET", `/api/videos/untagged/next?sort=${sort}&dir=${dir}`);
    if (r.id) location.href = `/player.html?id=${r.id}`;
  } catch (e) { showError(e); }
});
$("#prev").addEventListener("click", () => { page--; loadList().catch(showError); });
$("#next").addEventListener("click", () => { page++; loadList().catch(showError); });

renderNav("index");
Bulk.init({ table: "#list", onDone: refresh });
checkSystem();
Scan.init(refresh);
refresh();
