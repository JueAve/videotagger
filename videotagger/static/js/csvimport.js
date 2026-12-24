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
      reader.onerror = () => reject(new Error("Die Datei konnte nicht gelesen werden."));
      reader.readAsDataURL(file);
    });
  },

  async choose(file) {
    this.reset();
    if (file.size > 50 * 1024 * 1024) throw new Error("Die CSV-Datei ist zu groß (höchstens 50 MB).");
    if (!file.size) throw new Error("Die CSV-Datei ist leer.");
    $("#csv-name").textContent = file.name;
    this.content = await this.readFile(file);
    await this.preview();
  },

  reset() {
    this.request++;
    this.content = null;
    this.folders = {};
    $("#csv-name").textContent = "Keine Datei gewählt";
    $("#csv-preview").classList.add("hidden");
    $("#csv-preview").innerHTML = "";
  },

  async preview() {
    if (!this.content) return;
    const id = ++this.request;
    const box = $("#csv-preview");
    box.classList.remove("hidden");
    box.innerHTML = '<p class="muted small">Vorschau wird erstellt…</p>';
    try {
      const plan = await api("POST", "/api/import/csv/preview", this.options());
      if (id === this.request) box.innerHTML = this.render(plan);
    } catch (err) {
      if (id !== this.request) return;
      this.reset();
      throw err;
    }
  },

  count(n, one, many) { return `${fmtNumber(n)} ${n === 1 ? one : many}`; },

  render(p) {
    const work = p.changed + p.created;
    const facts = [
      `${this.count(p.changed, "Video wird", "Videos werden")} geändert`,
      p.created ? `${this.count(p.created, "Video wird", "Videos werden")} neu aufgenommen` : "",
      `${fmtNumber(p.unchanged)} unverändert`,
      p.problem_count ? `${this.count(p.problem_count, "Zeile wird", "Zeilen werden")} übersprungen` : "",
    ].filter(Boolean).join(" · ");
    const details = [
      p.tags_added ? `${this.count(p.tags_added, "Tag-Zuweisung", "Tag-Zuweisungen")} hinzu` : "",
      p.tags_removed ? `${this.count(p.tags_removed, "Tag-Zuweisung", "Tag-Zuweisungen")} entfernt` : "",
      p.ratings_set ? `${this.count(p.ratings_set, "Bewertung", "Bewertungen")} gesetzt` : "",
      p.ratings_removed ? `${this.count(p.ratings_removed, "Bewertung", "Bewertungen")} entfernt` : "",
    ].filter(Boolean).join(" · ");
    let html = this.folderTable(p) + `<p style="margin:0"><strong>${facts}</strong></p>`;
    if (details) html += `<p class="muted small" style="margin:4px 0 0">${details}</p>`;
    if (!p.unicode) {
      html += `<div class="notice small" style="margin:12px 0 0">Die Datei ist nicht als UTF-8 gespeichert. Sonderzeichen können
        dabei verloren gegangen sein. Bitte Tags und Dateinamen unten prüfen oder die Datei als „CSV UTF-8“ speichern.</div>`;
    }
    if (p.matched_by_name) {
      html += `<p class="small" style="margin:10px 0 0">${this.count(p.matched_by_name, "Video liegt", "Videos liegen")} inzwischen
        in einem anderen Ordner und ${p.matched_by_name === 1 ? "wurde" : "wurden"} über Dateiname und Größe zugeordnet.</p>`;
    }
    if (p.new_folders.length) {
      html += `<p class="small" style="margin:10px 0 0">Neue Videoordner: ${p.new_folders.map(f => `<code>${esc(f)}</code>`).join(", ")}</p>`;
    }
    if (p.new_tags.length) {
      html += `<p class="small" style="margin:10px 0 0">Neue Tags (${fmtNumber(p.new_tags.length)}): ${p.new_tags.map(esc).join(", ")}</p>`;
    }
    if (p.problems.length) html += this.problems(p);
    if (p.changes.length) html += this.changes(p, work);
    html += `<div class="row" style="margin-top:16px">
      <button class="primary" data-act="import" ${work ? "" : "disabled"}>${work ? "Importieren" : "Nichts zu importieren"}</button>
      <button data-act="cancel">Verwerfen</button></div>`;
    return html;
  },

  folderTable(p) {
    if (!p.folders.length) return "";
    return `<table style="margin-bottom:16px">
      <thead><tr><th>Ordner in der CSV</th><th>Ordner auf diesem Rechner</th><th style="text-align:right">Gefunden</th></tr></thead><tbody>
      ${p.folders.map(f => `<tr>
        <td class="path small">${esc(f.csv)}</td>
        <td><input type="text" style="width:100%" data-csv="${esc(f.csv)}" value="${esc(f.target)}"
          placeholder="z. B. D:\\Videos oder /mnt/videos" aria-label="Ordner auf diesem Rechner für ${esc(f.csv)}">
          ${f.error ? `<div class="small csv-error">${esc(f.error)}</div>` : ""}</td>
        <td class="num" style="white-space:nowrap">${fmtNumber(f.found)} von ${fmtNumber(f.videos)}</td></tr>`).join("")}
      </tbody></table>`;
  },

  problems(p) {
    const more = p.problem_count - p.problems.length;
    return `<details style="margin-top:12px" open><summary class="small">Übersprungene Zeilen (${fmtNumber(p.problem_count)})</summary>
      <div class="table-scroll" style="max-height:30vh; margin-top:8px"><table>
      <thead><tr><th>Zeile</th><th>Video</th><th>Grund</th></tr></thead><tbody>
      ${p.problems.map(r => `<tr><td class="num">${r.line}</td><td class="path small">${esc(r.name)}</td><td class="small">${esc(r.message)}</td></tr>`).join("")}
      </tbody></table></div>${more > 0 ? `<p class="muted small">und ${fmtNumber(more)} weitere</p>` : ""}
      ${p.not_found ? `<p class="muted small" style="margin:8px 0 0">Nicht gefundene Videos: Oben bei „Ordner auf diesem Rechner“
      angeben, wo die Dateien liegen.</p>` : ""}</details>`;
  },

  changes(p, work) {
    const more = work - p.changes.length;
    const stars = n => n ? `${n} ★` : "keine";
    return `<details style="margin-top:12px" open><summary class="small">Änderungen (${fmtNumber(work)})</summary>
      <div class="table-scroll" style="max-height:40vh; margin-top:8px"><table>
      <thead><tr><th>Video</th><th>Tags</th><th>Bewertung</th></tr></thead><tbody>
      ${p.changes.map(c => `<tr>
        <td class="path small" title="${esc(c.path)}">${esc(c.filename)}${c.new ? ' <span class="badge ok">neu</span>' : ""}</td>
        <td class="small">${[
          ...c.tags_added.map(t => `<span class="csv-add">+ ${esc(t)}</span>`),
          ...c.tags_removed.map(t => `<span class="csv-remove">− ${esc(t)}</span>`),
        ].join(" ")}</td>
        <td class="small" style="white-space:nowrap">${c.rating_before === c.rating_after ? "" :
          c.new ? stars(c.rating_after) : `${stars(c.rating_before)} → ${stars(c.rating_after)}`}</td></tr>`).join("")}
      </tbody></table></div>${more > 0 ? `<p class="muted small">und ${fmtNumber(more)} weitere</p>` : ""}</details>`;
  },

  async run(button) {
    button.disabled = true;
    try {
      const r = await api("POST", "/api/import/csv", this.options());
      this.reset();
      toast(`Import abgeschlossen: ${fmtNumber(r.changed)} geändert, ${fmtNumber(r.created)} neu` +
        (r.problem_count ? `, ${fmtNumber(r.problem_count)} übersprungen` : ""));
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
