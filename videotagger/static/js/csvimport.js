// CSV-Import unter Einstellungen → Videoordner: Datei wählen, Ordner zuordnen, Vorschau, übernehmen
"use strict";

const CsvImport = {
  content: null, // Dateiinhalt Base64-kodiert
  folders: {},   // Ordner der CSV → Ordner auf diesem Rechner
  request: 0,    // nur die Antwort der letzten Anfrage anzeigen

  options() {
    return {
      content: this.content,
      mode: $("input[name=csv-mode]:checked").value,
      folders: this.folders,
    };
  },

  readFile(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result.slice(reader.result.indexOf(",") + 1));
      reader.onerror = () => reject(new Error(t("csv.read_error")));
      reader.readAsDataURL(file);
    });
  },

  async choose(file) {
    this.reset();
    if (file.size > 50 * 1024 * 1024) throw new Error(t("csv_errors.too_big"));
    if (!file.size) throw new Error(t("csv.empty_file"));
    $("#csv-name").textContent = file.name;
    this.content = await this.readFile(file);
    await this.preview();
  },

  reset() {
    this.request++;
    this.content = null;
    this.folders = {};
    $("#csv-name").textContent = t("csv.no_file");
    $("#csv-preview").classList.add("hidden");
    $("#csv-preview").innerHTML = "";
  },

  async preview() {
    if (!this.content) return;
    const id = ++this.request;
    const box = $("#csv-preview");
    box.classList.remove("hidden");
    box.innerHTML = `<p class="muted small">${te("csv.loading")}</p>`;
    try {
      const plan = await api("POST", "/api/import/csv/preview", this.options());
      if (id === this.request) box.innerHTML = this.render(plan);
    } catch (err) {
      if (id !== this.request) return;
      this.reset();
      throw err;
    }
  },

  render(p) {
    const work = p.changed + p.created;
    const facts = [
      t("csv.videos_changed", { count: p.changed }),
      p.created ? t("csv.videos_created", { count: p.created }) : "",
      t("csv.unchanged", { count: p.unchanged }),
      p.problem_count ? t("csv.rows_skipped", { count: p.problem_count }) : "",
    ].filter(Boolean).join(" · ");
    const details = [
      p.tags_added ? t("csv.tags_added", { count: p.tags_added }) : "",
      p.tags_removed ? t("csv.tags_removed", { count: p.tags_removed }) : "",
      p.ratings_set ? t("csv.ratings_set", { count: p.ratings_set }) : "",
      p.ratings_removed ? t("csv.ratings_removed", { count: p.ratings_removed }) : "",
    ].filter(Boolean).join(" · ");
    let html = this.folderTable(p) + `<p style="margin:0"><strong>${esc(facts)}</strong></p>`;
    if (details) html += `<p class="muted small" style="margin:4px 0 0">${esc(details)}</p>`;
    if (!p.unicode) {
      html += `<div class="notice small" style="margin:12px 0 0">${te("csv.not_unicode")}</div>`;
    }
    if (p.matched_by_name) {
      html += `<p class="small" style="margin:10px 0 0">${te("csv.matched_by_name", { count: p.matched_by_name })}</p>`;
    }
    if (p.new_folders.length) {
      html += `<p class="small" style="margin:10px 0 0">${te("csv.new_folders")} ${p.new_folders.map(f => `<code>${esc(f)}</code>`).join(", ")}</p>`;
    }
    if (p.new_tags.length) {
      html += `<p class="small" style="margin:10px 0 0">${te("csv.new_tags", { count: p.new_tags.length })} ${p.new_tags.map(esc).join(", ")}</p>`;
    }
    if (p.problems.length) html += this.problems(p);
    if (p.changes.length) html += this.changes(p, work);
    html += `<div class="row" style="margin-top:16px">
      <button class="primary" data-act="import" ${work ? "" : "disabled"}>${te(work ? "csv.import" : "csv.nothing")}</button>
      <button data-act="cancel">${te("csv.discard")}</button></div>`;
    return html;
  },

  folderTable(p) {
    if (!p.folders.length) return "";
    return `<table style="margin-bottom:16px">
      <thead><tr><th>${te("csv.folder_csv")}</th><th>${te("csv.folder_here")}</th><th style="text-align:right">${te("csv.found")}</th></tr></thead><tbody>
      ${p.folders.map(f => `<tr>
        <td class="path small">${esc(f.csv)}</td>
        <td><input type="text" style="width:100%" data-csv="${esc(f.csv)}" value="${esc(f.target)}"
          placeholder="${te("csv.folder_placeholder")}" aria-label="${te("csv.folder_here_for", { folder: f.csv })}">
          ${f.error ? `<div class="small csv-error">${esc(f.error)}</div>` : ""}</td>
        <td class="num" style="white-space:nowrap">${te("csv.found_of", { found: f.found, videos: f.videos })}</td></tr>`).join("")}
      </tbody></table>`;
  },

  problems(p) {
    const more = p.problem_count - p.problems.length;
    return `<details style="margin-top:12px" open><summary class="small">${te("csv.skipped_rows", { count: p.problem_count })}</summary>
      <div class="table-scroll" style="max-height:30vh; margin-top:8px"><table>
      <thead><tr><th>${te("csv.line")}</th><th>${te("common.video")}</th><th>${te("csv.reason")}</th></tr></thead><tbody>
      ${p.problems.map(r => `<tr><td class="num">${r.line}</td><td class="path small">${esc(r.name)}</td><td class="small">${esc(r.message)}</td></tr>`).join("")}
      </tbody></table></div>${more > 0 ? `<p class="muted small">${te("csv.more", { count: more })}</p>` : ""}
      ${p.not_found ? `<p class="muted small" style="margin:8px 0 0">${te("csv.not_found_hint")}</p>` : ""}</details>`;
  },

  changes(p, work) {
    const more = work - p.changes.length;
    const stars = n => n ? `${n} ★` : te("csv.rating_none");
    return `<details style="margin-top:12px" open><summary class="small">${te("csv.changes", { count: work })}</summary>
      <div class="table-scroll" style="max-height:40vh; margin-top:8px"><table>
      <thead><tr><th>${te("common.video")}</th><th>${te("common.tags")}</th><th>${te("common.rating")}</th></tr></thead><tbody>
      ${p.changes.map(c => `<tr>
        <td class="path small" title="${esc(c.path)}">${esc(c.filename)}${c.new ? ` <span class="badge ok">${te("csv.badge_new")}</span>` : ""}</td>
        <td class="small">${[
          ...c.tags_added.map(name => `<span class="csv-add">+ ${esc(name)}</span>`),
          ...c.tags_removed.map(name => `<span class="csv-remove">− ${esc(name)}</span>`),
        ].join(" ")}</td>
        <td class="small" style="white-space:nowrap">${c.rating_before === c.rating_after ? "" :
          c.new ? stars(c.rating_after) : `${stars(c.rating_before)} → ${stars(c.rating_after)}`}</td></tr>`).join("")}
      </tbody></table></div>${more > 0 ? `<p class="muted small">${te("csv.more", { count: more })}</p>` : ""}</details>`;
  },

  async run(button) {
    button.disabled = true;
    try {
      const r = await api("POST", "/api/import/csv", this.options());
      this.reset();
      toast(t(r.problem_count ? "csv.done_skipped" : "csv.done",
        { changed: r.changed, created: r.created, skipped: r.problem_count }));
      await refresh();
      // Neue Videos sind erst nach einem Scan vollständig erfasst und sichtbar
      if (r.created) await Scan.start();
    } finally {
      button.disabled = false;
    }
  },
};

function openCsvImport(open) {
  $("#csv-import").classList.toggle("hidden", !open);
  $("#csv-open").setAttribute("aria-expanded", String(open));
}
$("#csv-open").addEventListener("click", () => openCsvImport($("#csv-import").classList.contains("hidden")));
if (location.hash === "#csv-import") openCsvImport(true); // Link von der Suchseite
$("#csv-preview").addEventListener("change", e => {
  if (!e.target.dataset.csv) return;
  CsvImport.folders[e.target.dataset.csv] = e.target.value;
  CsvImport.preview().catch(showError);
});
$("#csv-choose").addEventListener("click", () => $("#csv-file").click());
$("#csv-file").addEventListener("change", e => {
  const file = e.target.files[0];
  e.target.value = ""; // dieselbe Datei nach dem Bearbeiten erneut wählbar
  if (file) CsvImport.choose(file).catch(showError);
});
for (const el of document.querySelectorAll("input[name=csv-mode]")) {
  el.addEventListener("change", () => CsvImport.preview().catch(showError));
}
$("#csv-preview").addEventListener("click", e => {
  const btn = e.target.closest("button[data-act]");
  if (!btn) return;
  if (btn.dataset.act === "cancel") CsvImport.reset();
  else CsvImport.run(btn).catch(showError);
});
