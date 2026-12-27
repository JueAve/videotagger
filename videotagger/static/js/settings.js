"use strict";

let folders = [];
let missingPage = 1;

async function loadFolders() {
  folders = await api("GET", "/api/folders");
  $("#folder-list").innerHTML = folders.length ? folders.map(f => `
    <tr data-id="${f.id}">
      <td class="path">${esc(f.path)}</td>
      <td>${f.reachable ? `<span class="badge ok">${te("settings.reachable")}</span>` : `<span class="badge error">${te("settings.unreachable")}</span>`}</td>
      <td class="num">${fmtNumber(f.videos)}</td>
      <td class="num">${fmtNumber(f.missing)}</td>
      <td><input type="checkbox" data-act="toggle" ${f.enabled ? "checked" : ""} title="${te("settings.toggle_title")}"></td>
      <td style="white-space:nowrap">
        <button class="link" data-act="move" title="${te("settings.move_title")}">${te("settings.move")}</button>
        <button class="link danger" data-act="delete">${te("common.remove")}</button>
      </td>
    </tr>`).join("")
    : `<tr><td colspan="6" class="empty">${te("settings.no_folder")}</td></tr>`;
}

async function loadMissing() {
  const data = await api("GET", `/api/missing?page=${missingPage}`);
  const pages = Math.max(1, Math.ceil(data.total / data.page_size));
  if (missingPage > pages) { missingPage = pages; return loadMissing(); }
  $("#missing-list").innerHTML = data.items.length ? data.items.map(v => `
    <tr data-id="${v.id}">
      <td class="path">${esc(v.path)}</td>
      <td class="num">${v.tag_count}</td>
      <td class="date">${fmtDate(v.last_seen_at)}</td>
      <td><button class="link danger" data-act="remove">${te("settings.remove_missing")}</button></td>
    </tr>`).join("")
    : `<tr><td colspan="4" class="empty">${te("settings.no_missing")}</td></tr>`;
  $("#missing-info").textContent = data.total ? t("common.page_videos", { page: missingPage, pages, videos: t("common.videos", { count: data.total }) }) : "";
  $("#missing-prev").disabled = missingPage <= 1;
  $("#missing-next").disabled = missingPage >= pages;
  $("#remove-all-missing").disabled = !data.total;
}

async function loadReview() {
  const list = await api("GET", "/api/review");
  $("#review").classList.toggle("hidden", !list.length);
  $("#review-list").innerHTML = list.map(r => `
    <div class="panel" style="margin-bottom:10px; padding:12px">
      <div><strong>${te("settings.found_file")}</strong> <span class="path">${esc(r.path)}</span></div>
      <table style="margin-top:6px">
        ${r.candidates.map(c => `<tr>
          <td class="path small">${esc(c.path)}</td>
          <td class="num small">${te("settings.tag_count", { count: c.tags })}</td>
          <td><button class="link" data-video="${r.video_id}" data-missing="${c.id}">${te("settings.assign")}</button></td>
        </tr>`).join("")}
      </table>
    </div>`).join("");
}

function showDeleteMode(permanent) {
  $(`input[name=delete-mode][value=${permanent ? "permanent" : "trash"}]`).checked = true;
}

async function loadSettings() {
  const s = await api("GET", "/api/settings");
  // Eine gespeicherte Sprache, deren Datei nicht mehr installiert ist, verhält sich wie „auto“
  $("#language").value = VT_I18N.languages.some(l => l.code === s.language) ? s.language : "auto";
  $("#extensions").value = s.extensions.join(", ");
  $("#scan-on-start").checked = !!s.scan_on_start;
  $("#cut-backup").checked = !!s.cut_backup;
  $("#cut-trash").checked = s.cut_trash !== false;
  $("#cut-trash").disabled = !!s.cut_backup;
  showDeleteMode(s.delete_permanently);
  const sys = await api("GET", "/api/system");
  const rows = [
    [t("settings.version"), sys.version],
    ["FFmpeg", sys.ffmpeg || t("settings.not_found")],
    ["FFprobe", sys.ffprobe || t("settings.not_found")],
    [t("settings.database"), sys.database],
    [t("settings.log_file"), sys.log_file || "–"],
  ];
  // Eigennamen, deshalb nur die Bezeichnung übersetzt
  rows.push([t("settings.license"), "CC0 1.0 (Public Domain)"]);
  $("#system").innerHTML = rows.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("");
}

async function refresh() {
  await Promise.all([loadFolders(), loadMissing(), loadReview()]);
}

$("#add-folder").addEventListener("submit", async e => {
  e.preventDefault();
  try {
    const r = await api("POST", "/api/folders", { path: $("#folder-path").value });
    $("#folder-path").value = "";
    await loadFolders();
    const scan = await confirmBox(t("settings.folder_added_title"),
      t("settings.folder_added_text", { path: r.path }), t("scan.start"));
    if (scan) Scan.start();
  } catch (err) { showError(err); }
});

$("#folder-list").addEventListener("change", async e => {
  if (e.target.dataset.act !== "toggle") return;
  const id = Number(e.target.closest("tr").dataset.id);
  try {
    await api("PATCH", `/api/folders/${id}`, { enabled: e.target.checked });
    await loadFolders();
  } catch (err) { e.target.checked = !e.target.checked; showError(err); }
});

$("#folder-list").addEventListener("click", async e => {
  const btn = e.target.closest("button[data-act]");
  if (!btn) return;
  const folder = folders.find(f => f.id === Number(btn.closest("tr").dataset.id));
  try {
    if (btn.dataset.act === "move") {
      const path = await promptBox(t("settings.move_dialog_title"), folder.path, t("settings.move_dialog_text"));
      if (path === null || path.trim() === folder.path) return;
      const r = await api("PATCH", `/api/folders/${folder.id}`, { path });
      toast(t("settings.moved", { count: r.videos_updated }));
    } else if (btn.dataset.act === "delete") {
      const total = folder.videos + folder.missing;
      const choice = await choose({
        title: t("settings.folder_remove_title"),
        text: t("settings.folder_remove_text", { count: total, path: folder.path }),
        buttons: [
          { label: t("common.cancel"), value: null },
          { label: t("settings.folder_keep_videos"), value: "keep" },
          { label: t("settings.folder_remove_videos"), value: "delete", className: "primary danger" },
        ],
      });
      if (!choice) return;
      await api("DELETE", `/api/folders/${folder.id}`, { delete_videos: choice === "delete" });
      toast(t("settings.folder_removed"));
    }
    await refresh();
  } catch (err) { showError(err); }
});

$("#missing-list").addEventListener("click", async e => {
  const btn = e.target.closest("button[data-act=remove]");
  if (!btn) return;
  const id = btn.closest("tr").dataset.id;
  try {
    if (!(await confirmBox(t("settings.missing_remove_title"), t("settings.missing_remove_text"), t("common.remove"), true))) return;
    await api("DELETE", `/api/missing/${id}`);
    await loadMissing();
  } catch (err) { showError(err); }
});

$("#remove-all-missing").addEventListener("click", async () => {
  try {
    if (!(await confirmBox(t("settings.missing_all_title"), t("settings.missing_all_text"), t("settings.missing_all_ok"), true))) return;
    const r = await api("DELETE", "/api/missing");
    toast(t("settings.missing_removed", { count: r.removed }));
    await refresh();
  } catch (err) { showError(err); }
});
$("#missing-prev").addEventListener("click", () => { missingPage--; loadMissing().catch(showError); });
$("#missing-next").addEventListener("click", () => { missingPage++; loadMissing().catch(showError); });

$("#review-list").addEventListener("click", async e => {
  const btn = e.target.closest("button[data-missing]");
  if (!btn) return;
  try {
    await api("POST", "/api/review", { video_id: Number(btn.dataset.video), missing_id: Number(btn.dataset.missing) });
    toast(t("settings.assigned"));
    await refresh();
  } catch (err) { showError(err); }
});

// Auswahl aus den installierten Sprachen (eine Datei je Sprache in videotagger/locales)
$("#language").insertAdjacentHTML("beforeend", VT_I18N.languages.map(l =>
  `<option value="${esc(l.code)}" lang="${esc(l.code)}">${esc(l.name)}</option>`).join(""));
$("#language").addEventListener("change", async e => {
  try {
    await api("PUT", "/api/settings", { language: e.target.value });
    location.reload(); // alle Texte der Seite neu aufbauen
  } catch (err) { showError(err); }
});

$("#ext-form").addEventListener("submit", async e => {
  e.preventDefault();
  try {
    const s = await api("PUT", "/api/settings", { extensions: $("#extensions").value.split(",") });
    $("#extensions").value = s.extensions.join(", ");
    toast(t("common.saved"));
  } catch (err) { showError(err); }
});

$("#scan-on-start").addEventListener("change", async e => {
  try {
    await api("PUT", "/api/settings", { scan_on_start: e.target.checked });
    toast(t(e.target.checked ? "settings.scan_on_start_on" : "settings.scan_on_start_off"));
  } catch (err) { e.target.checked = !e.target.checked; showError(err); }
});

$("#cut-backup").addEventListener("change", async e => {
  $("#cut-trash").disabled = e.target.checked;
  try {
    await api("PUT", "/api/settings", { cut_backup: e.target.checked });
    toast(t(e.target.checked ? "settings.cut_backup_on" : "settings.cut_backup_off"));
  } catch (err) { e.target.checked = !e.target.checked; $("#cut-trash").disabled = e.target.checked; showError(err); }
});

$("#cut-trash").addEventListener("change", async e => {
  try {
    await api("PUT", "/api/settings", { cut_trash: e.target.checked });
    toast(t(e.target.checked ? "settings.cut_trash_on" : "settings.cut_trash_off"));
  } catch (err) { e.target.checked = !e.target.checked; showError(err); }
});

// Endgültig löschen gilt nur bis zum Beenden von VideoTagger, der Server speichert es nicht
$("#delete-panel").addEventListener("change", async e => {
  const permanent = e.target.value === "permanent";
  try {
    await api("PUT", "/api/settings", { delete_permanently: permanent });
    toast(t(permanent ? "settings.delete_permanent_on" : "settings.delete_trash_on"));
  } catch (err) { showDeleteMode(!permanent); showError(err); }
});

renderNav("settings");
checkSystem();
Scan.init(() => refresh().catch(showError));
refresh().then(loadSettings).then(() => {
  if (location.hash) document.querySelector(location.hash)?.scrollIntoView();
}).catch(showError);

$("#btn-quit").addEventListener("click", async () => {
  if (!(await confirmBox(t("settings.quit_confirm_title"), t("settings.quit_confirm_text"), t("settings.quit_confirm_ok"), true))) return;
  try {
    await api("POST", "/api/shutdown", {});
    document.querySelector("main").innerHTML =
      `<div class="panel"><h2>${te("settings.quit_done")}</h2><p class="muted">${te("settings.quit_done_hint")}</p></div>`;
  } catch (e) { showError(e); }
});
