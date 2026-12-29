"use strict";

let tags = [];
let sortKey = "name";
let sortDir = 1;

function render() {
  const q = $("#filter").value.trim().toLocaleLowerCase(LOCALE);
  let list = tags.filter(t => !q || t.name.toLocaleLowerCase(LOCALE).includes(q) ||
    (t.description || "").toLocaleLowerCase(LOCALE).includes(q));
  list.sort((a, b) => sortKey === "videos"
    ? (a.videos - b.videos) * sortDir || a.name.localeCompare(b.name, LOCALE)
    : a.name.localeCompare(b.name, LOCALE, { sensitivity: "base" }) * sortDir);
  $("#count").textContent = t("tags.count", { shown: list.length, count: tags.length });
  $("#list").innerHTML = list.length ? list.map(tag => `
    <tr data-id="${tag.id}">
      <td><a href="/search.html?q=${encodeURIComponent(/\s/.test(tag.name) ? `"${tag.name}"` : tag.name)}" title="${te("tags.search_title")}"><strong>${esc(tag.name)}</strong></a></td>
      <td class="muted">${esc(tag.description || "")}</td>
      <td class="num">${fmtNumber(tag.videos)}</td>
      <td style="white-space:nowrap">
        <button class="link" data-act="rename">${te("tags.rename")}</button>
        <button class="link" data-act="desc">${te("tags.description")}</button>
        <button class="link danger" data-act="delete">${te("common.delete")}</button>
      </td>
    </tr>`).join("")
    : `<tr><td colspan="4" class="empty">${te(tags.length ? "tags.no_match" : "tags.none")}</td></tr>`;
}

async function load() {
  tags = await api("GET", "/api/tags");
  render();
}

// Löschen und Zusammenführen betreffen auch Videos in nicht aktiven Ordnern, die Übersicht zählt sie nicht mit
const hiddenNote = tag => tag.hidden ? "\n\n" + t("tags.hidden_note", { count: tag.hidden }) : "";

async function rename(tag) {
  const name = await promptBox(t("tags.rename_title", { name: tag.name }), tag.name);
  if (name === null || name.trim() === tag.name) return;
  try {
    await api("PATCH", `/api/tags/${tag.id}`, { name });
    toast(t("tags.renamed"));
  } catch (e) {
    if (e.status !== 409 || !e.data.merge_target) throw e;
    const target = e.data.merge_target;
    const ok = await confirmBox(t("tags.merge_title"),
      t("tags.merge_text", { name: tag.name, target: target.name, videos: t("common.videos", { count: tag.videos + tag.hidden }) }) + hiddenNote(tag),
      t("tags.merge_ok"));
    if (!ok) return;
    await api("PATCH", `/api/tags/${tag.id}`, { name, merge: true });
    toast(t("tags.merged"));
  }
}

async function editDescription(tag) {
  const desc = await promptBox(t("tags.description_title", { name: tag.name }), tag.description || "");
  if (desc === null) return;
  await api("PATCH", `/api/tags/${tag.id}`, { description: desc });
}

async function remove(tag) {
  const total = tag.videos + tag.hidden;
  const text = total
    ? t("tags.delete_text", { count: total }) + hiddenNote(tag)
    : t("tags.delete_text_unused");
  if (!(await confirmBox(t("tags.delete_title", { name: tag.name }), text, t("common.delete"), true))) return;
  await api("DELETE", `/api/tags/${tag.id}`);
  toast(t("tags.deleted"));
}

$("#list").addEventListener("click", async e => {
  const btn = e.target.closest("button[data-act]");
  if (!btn) return;
  const tag = tags.find(t => t.id === Number(btn.closest("tr").dataset.id));
  try {
    if (btn.dataset.act === "rename") await rename(tag);
    else if (btn.dataset.act === "desc") await editDescription(tag);
    else if (btn.dataset.act === "delete") await remove(tag);
    await load();
  } catch (err) { showError(err); }
});

$("#new-tag").addEventListener("submit", async e => {
  e.preventDefault();
  try {
    await api("POST", "/api/tags", { name: $("#new-name").value, description: $("#new-desc").value });
    $("#new-name").value = "";
    $("#new-desc").value = "";
    await load();
    toast(t("tags.created"));
  } catch (err) { showError(err); }
});

$("#filter").addEventListener("input", render);
document.querySelectorAll("th.sortable").forEach(th => th.addEventListener("click", () => {
  if (sortKey === th.dataset.sort) sortDir = -sortDir;
  else { sortKey = th.dataset.sort; sortDir = sortKey === "videos" ? -1 : 1; }
  render();
}));

renderNav("tags");
load().catch(showError);
