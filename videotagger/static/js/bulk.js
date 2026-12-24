"use strict";

// Mehrfachauswahl: Checkboxen in einer Videotabelle und eine Leiste, um allen
// ausgewählten Videos auf einmal Tags hinzuzufügen oder zu entfernen.
// Benutzung: Bulk.init({ table: "#tabelle", onDone: neuLaden });
//            nach jedem Neuzeichnen der Tabelle: Bulk.decorate();
const Bulk = (() => {
  const selected = new Set();
  let table, onDone, lastIndex = null;
  let allTags = [];
  let picked = []; // [{id?, name}]

  function init(opts) {
    table = $(opts.table).closest("table");
    onDone = opts.onDone;
    const th = document.createElement("th");
    th.className = "sel";
    th.innerHTML = `<input type="checkbox" id="bulk-all" title="${te("bulk.select_page")}" aria-label="${te("bulk.select_all")}">`;
    table.querySelector("thead tr").prepend(th);
    $("#bulk-all").addEventListener("change", e => {
      rows().forEach(tr => toggle(Number(tr.dataset.id), e.target.checked));
      sync();
    });
    table.querySelector("tbody").addEventListener("click", e => {
      const box = e.target.closest("input[data-sel]");
      if (!box) return;
      const list = rows();
      const idx = list.findIndex(tr => tr.dataset.id === box.dataset.sel);
      // Umschalt+Klick wählt einen Bereich
      if (e.shiftKey && lastIndex !== null) {
        const [a, b] = [Math.min(lastIndex, idx), Math.max(lastIndex, idx)];
        list.slice(a, b + 1).forEach(tr => toggle(Number(tr.dataset.id), box.checked));
      } else toggle(Number(box.dataset.sel), box.checked);
      lastIndex = idx;
      sync();
    });
    buildBar();
  }

  function rows() { return [...table.querySelectorAll("tbody tr[data-id]")]; }
  function toggle(id, on) { on ? selected.add(id) : selected.delete(id); }

  function decorate() {
    table.querySelectorAll("tbody tr").forEach(tr => {
      if (tr.querySelector("td.sel")) return;
      const td = document.createElement("td");
      td.className = "sel";
      if (tr.dataset.id) td.innerHTML = `<label><input type="checkbox" data-sel="${tr.dataset.id}" aria-label="${te("bulk.select")}"></label>`;
      else {
        const only = tr.querySelector("td[colspan]");
        if (only) { only.colSpan += 1; return; }
      }
      tr.prepend(td);
    });
    lastIndex = null;
    sync();
  }

  function sync() {
    const list = rows();
    list.forEach(tr => {
      const on = selected.has(Number(tr.dataset.id));
      tr.classList.toggle("selected", on);
      const box = tr.querySelector("input[data-sel]");
      if (box) box.checked = on;
    });
    const onPage = list.filter(tr => selected.has(Number(tr.dataset.id))).length;
    const all = $("#bulk-all");
    all.checked = list.length > 0 && onPage === list.length;
    all.indeterminate = onPage > 0 && onPage < list.length;
    $("#bulk-bar").classList.toggle("hidden", selected.size === 0);
    $("#bulk-count").textContent = t("bulk.selected", { count: selected.size });
    renderPicked();
  }

  function buildBar() {
    const bar = document.createElement("div");
    bar.id = "bulk-bar";
    bar.className = "bulk-bar hidden";
    bar.innerHTML = `
      <strong id="bulk-count"></strong>
      <div class="bulk-tags">
        <div id="bulk-picked" class="chips"></div>
        <input id="bulk-input" type="text" list="bulk-taglist" placeholder="${te("bulk.input_placeholder")}" autocomplete="off" maxlength="64">
        <datalist id="bulk-taglist"></datalist>
      </div>
      <button id="bulk-add" class="primary" title="${te("bulk.add_title")}">${te("bulk.add")}</button>
      <button id="bulk-remove" title="${te("bulk.remove_title")}">${te("common.remove")}</button>
      <button id="bulk-clear" class="link" title="${te("bulk.clear_title")}">${te("bulk.clear")}</button>`;
    document.body.append(bar);
    const input = $("#bulk-input");
    input.addEventListener("focus", loadTags);
    input.addEventListener("keydown", e => {
      if (e.key === "Enter") { e.preventDefault(); pick(input.value); }
      else if (e.key === "Backspace" && !input.value && picked.length) { picked.pop(); renderPicked(); }
    });
    // Auswahl aus der Vorschlagsliste übernimmt den Tag direkt
    input.addEventListener("input", e => {
      if (e.inputType === "insertReplacementText" || allTags.some(t => t.name === input.value && !e.inputType)) pick(input.value);
    });
    $("#bulk-picked").addEventListener("click", e => {
      const b = e.target.closest("button[data-i]");
      if (b) { picked.splice(Number(b.dataset.i), 1); renderPicked(); }
    });
    $("#bulk-add").addEventListener("click", () => apply("add").catch(showError));
    $("#bulk-remove").addEventListener("click", () => apply("remove").catch(showError));
    $("#bulk-clear").addEventListener("click", clear);
    document.addEventListener("keydown", e => {
      if (e.key === "Escape" && selected.size && !document.querySelector("dialog[open]")) clear();
    });
  }

  async function loadTags() {
    allTags = await api("GET", "/api/tags");
    $("#bulk-taglist").innerHTML = allTags.map(t => `<option value="${esc(t.name)}">`).join("");
  }

  function pick(raw) {
    const name = raw.trim();
    $("#bulk-input").value = "";
    if (!name) return;
    const tag = allTags.find(t => t.name.toLowerCase() === name.toLowerCase());
    const entry = tag ? { id: tag.id, name: tag.name } : { name };
    if (!picked.some(p => p.name.toLowerCase() === entry.name.toLowerCase())) picked.push(entry);
    renderPicked();
  }

  function renderPicked() {
    const box = $("#bulk-picked");
    if (!box) return;
    box.innerHTML = picked.map((tag, i) =>
      `<span class="chip${tag.id ? "" : " new"}" title="${tag.id ? "" : te("bulk.new_tag")}">${esc(tag.name)}<button data-i="${i}" title="${te("common.remove")}">×</button></span>`).join("");
    $("#bulk-add").disabled = $("#bulk-remove").disabled = !picked.length;
  }

  const quoted = list => list.map(p => t("common.quoted", { text: p.name })).join(", ");

  async function apply(mode) {
    const pending = $("#bulk-input").value.trim();
    if (pending) pick(pending);
    if (!picked.length || !selected.size) return;
    const fresh = picked.filter(t => !t.id);
    if (mode === "remove" && fresh.length) {
      toast(t("bulk.unknown_ignored", { tags: fresh.map(f => f.name).join(", ") }), true);
    }
    if (mode === "add" && fresh.length) {
      if (!(await confirmBox(t("bulk.create_title"),
        t("bulk.create_text", { count: fresh.length, tags: quoted(fresh) }), t("common.create")))) return;
      for (const f of fresh) f.id = (await api("POST", "/api/tags", { name: f.name })).id;
    }
    const ids = picked.filter(t => t.id).map(t => t.id);
    if (!ids.length) return;
    const n = selected.size;
    if (mode === "remove" && !(await confirmBox(t("bulk.remove_confirm_title"),
      t("bulk.remove_confirm_text", { count: n, tags: quoted(picked.filter(p => p.id)) }), t("common.remove"), true))) return;
    const r = await api("POST", "/api/videos/tags", { video_ids: [...selected], [mode]: ids });
    if (mode === "add") rememberRecent(picked.filter(t => t.id).reverse());
    toast(mode === "add"
      ? t("bulk.tagged", { count: r.videos, added: fmtNumber(r.added) })
      : t("bulk.removed", { count: r.removed }));
    picked = [];
    selected.clear();
    sync();
    if (onDone) onDone();
  }

  function clear() { selected.clear(); picked = []; sync(); }

  return { init, decorate, clear };
})();
