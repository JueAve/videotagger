"use strict";

let folders = [];
let missingPage = 1;

async function loadFolders() {
  folders = await api("GET", "/api/folders");
  $("#folder-list").innerHTML = folders.length ? folders.map(f => `
    <tr data-id="${f.id}">
      <td class="path">${esc(f.path)}</td>
      <td>${f.reachable ? '<span class="badge ok">erreichbar</span>' : '<span class="badge error">nicht erreichbar</span>'}</td>
      <td class="num">${fmtNumber(f.videos)}</td>
      <td class="num">${fmtNumber(f.missing)}</td>
      <td><input type="checkbox" data-act="toggle" ${f.enabled ? "checked" : ""} title="Ordner aktivieren/deaktivieren"></td>
      <td style="white-space:nowrap">
        <button class="link" data-act="move" title="Pfad ändern, z. B. wenn sich der Laufwerksbuchstabe geändert hat">Umziehen</button>
        <button class="link danger" data-act="delete">Entfernen</button>
      </td>
    </tr>`).join("")
    : `<tr><td colspan="6" class="empty">Noch kein Ordner eingetragen.</td></tr>`;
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
      <td><button class="link danger" data-act="remove">Endgültig entfernen</button></td>
    </tr>`).join("")
    : `<tr><td colspan="4" class="empty">Keine fehlenden Videos.</td></tr>`;
  $("#missing-info").textContent = data.total ? `Seite ${missingPage} von ${pages} · ${fmtNumber(data.total)} Videos` : "";
  $("#missing-prev").disabled = missingPage <= 1;
  $("#missing-next").disabled = missingPage >= pages;
  $("#remove-all-missing").disabled = !data.total;
}

async function loadReview() {
  const list = await api("GET", "/api/review");
  $("#review").classList.toggle("hidden", !list.length);
  $("#review-list").innerHTML = list.map(r => `
    <div class="panel" style="margin-bottom:10px; padding:12px">
      <div><strong>Gefundene Datei:</strong> <span class="path">${esc(r.path)}</span></div>
      <table style="margin-top:6px">
        ${r.candidates.map(c => `<tr>
          <td class="path small">${esc(c.path)}</td>
          <td class="num small">${c.tags} Tags</td>
          <td><button class="link" data-video="${r.video_id}" data-missing="${c.id}">Diesem Eintrag zuordnen</button></td>
        </tr>`).join("")}
      </table>
    </div>`).join("");
}

async function loadSettings() {
  const s = await api("GET", "/api/settings");
  $("#extensions").value = s.extensions.join(", ");
  $("#scan-on-start").checked = !!s.scan_on_start;
  $("#cut-backup").checked = !!s.cut_backup;
  $("#cut-trash").checked = s.cut_trash !== false;
  $("#cut-trash").disabled = !!s.cut_backup;
  const sys = await api("GET", "/api/system");
  const rows = [
    ["Version", sys.version],
    ["FFmpeg", sys.ffmpeg || "nicht gefunden"],
    ["FFprobe", sys.ffprobe || "nicht gefunden"],
    ["Datenbank", sys.database],
    ["Log-Datei", sys.log_file || "–"],
  ];
  $("#system").innerHTML = rows.map(([k, v]) => `<dt>${k}</dt><dd>${esc(v)}</dd>`).join("");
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
    const scan = await confirmBox("Ordner hinzugefügt", `${r.path}\n\nJetzt einen Scan starten?`, "Scan starten");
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
      const path = await promptBox("Stammverzeichnis umziehen", folder.path,
        "Neuer Pfad des Ordners, z. B. nach geändertem Laufwerksbuchstaben. Alle Videopfade werden umgeschrieben, Tags bleiben erhalten.");
      if (path === null || path.trim() === folder.path) return;
      const r = await api("PATCH", `/api/folders/${folder.id}`, { path });
      toast(`${fmtNumber(r.videos_updated)} Videopfade umgeschrieben`);
    } else if (btn.dataset.act === "delete") {
      const total = folder.videos + folder.missing;
      const choice = await choose({
        title: "Ordner entfernen?",
        text: `${folder.path}\n\nSollen die ${fmtNumber(total)} Videos dieses Ordners samt Tags ebenfalls entfernt werden?` +
          `\n\nBehaltene Videos werden als fehlend geführt und beim erneuten Hinzufügen des Ordners wiedererkannt.`,
        buttons: [
          { label: "Abbrechen", value: null },
          { label: "Videos behalten", value: "keep" },
          { label: "Videos und Tags entfernen", value: "delete", className: "primary danger" },
        ],
      });
      if (!choice) return;
      await api("DELETE", `/api/folders/${folder.id}`, { delete_videos: choice === "delete" });
      toast("Ordner entfernt");
    }
    await refresh();
  } catch (err) { showError(err); }
});

$("#missing-list").addEventListener("click", async e => {
  const btn = e.target.closest("button[data-act=remove]");
  if (!btn) return;
  const id = btn.closest("tr").dataset.id;
  try {
    if (!(await confirmBox("Video endgültig entfernen?", "Der Eintrag und seine Tags werden aus der Datenbank gelöscht. Die Datei selbst ist nicht betroffen.", "Entfernen", true))) return;
    await api("DELETE", `/api/missing/${id}`);
    await loadMissing();
  } catch (err) { showError(err); }
});

$("#remove-all-missing").addEventListener("click", async () => {
  try {
    if (!(await confirmBox("Alle fehlenden Videos entfernen?", "Alle fehlenden Einträge und ihre Tags werden aus der Datenbank gelöscht.", "Alle entfernen", true))) return;
    const r = await api("DELETE", "/api/missing");
    toast(`${fmtNumber(r.removed)} Einträge entfernt`);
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
    toast("Zugeordnet");
    await refresh();
  } catch (err) { showError(err); }
});

$("#ext-form").addEventListener("submit", async e => {
  e.preventDefault();
  try {
    const s = await api("PUT", "/api/settings", { extensions: $("#extensions").value.split(",") });
    $("#extensions").value = s.extensions.join(", ");
    toast("Gespeichert");
  } catch (err) { showError(err); }
});

$("#scan-on-start").addEventListener("change", async e => {
  try {
    await api("PUT", "/api/settings", { scan_on_start: e.target.checked });
    toast(e.target.checked ? "Scan beim Start aktiviert" : "Scan beim Start deaktiviert");
  } catch (err) { e.target.checked = !e.target.checked; showError(err); }
});

$("#cut-backup").addEventListener("change", async e => {
  $("#cut-trash").disabled = e.target.checked;
  try {
    await api("PUT", "/api/settings", { cut_backup: e.target.checked });
    toast(e.target.checked ? "Sicherheitskopie beim Schneiden aktiviert" : "Sicherheitskopie beim Schneiden deaktiviert");
  } catch (err) { e.target.checked = !e.target.checked; $("#cut-trash").disabled = e.target.checked; showError(err); }
});

$("#cut-trash").addEventListener("change", async e => {
  try {
    await api("PUT", "/api/settings", { cut_trash: e.target.checked });
    toast(e.target.checked ? "Original kommt beim Schneiden in den Papierkorb" : "Original wird beim Schneiden endgültig gelöscht");
  } catch (err) { e.target.checked = !e.target.checked; showError(err); }
});

renderNav("settings");
checkSystem();
Scan.init(() => refresh().catch(showError));
refresh().then(loadSettings).then(() => {
  if (location.hash) document.querySelector(location.hash)?.scrollIntoView();
}).catch(showError);

$("#btn-quit").addEventListener("click", async () => {
  if (!(await confirmBox("VideoTagger beenden?", "Der Server wird beendet. Zum erneuten Öffnen VideoTagger wieder starten.", "Beenden", true))) return;
  try {
    await api("POST", "/api/shutdown", {});
    document.querySelector("main").innerHTML =
      '<div class="panel"><h2>VideoTagger wurde beendet</h2><p class="muted">Dieses Fenster kann geschlossen werden.</p></div>';
  } catch (e) { showError(e); }
});
