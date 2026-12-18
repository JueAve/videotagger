"use strict";

let tags = [];
let sortKey = "name";
let sortDir = 1;

function render() {
  const q = $("#filter").value.trim().toLocaleLowerCase("de");
  let list = tags.filter(t => !q || t.name.toLocaleLowerCase("de").includes(q) ||
    (t.description || "").toLocaleLowerCase("de").includes(q));
  list.sort((a, b) => sortKey === "videos"
    ? (a.videos - b.videos) * sortDir || a.name.localeCompare(b.name, "de")
    : a.name.localeCompare(b.name, "de", { sensitivity: "base" }) * sortDir);
  $("#count").textContent = `${list.length} von ${tags.length} Tags`;
  $("#list").innerHTML = list.length ? list.map(t => `
    <tr data-id="${t.id}">
      <td><a href="/search.html?q=${encodeURIComponent(/\s/.test(t.name) ? `"${t.name}"` : t.name)}" title="Videos mit diesem Tag suchen"><strong>${esc(t.name)}</strong></a></td>
      <td class="muted">${esc(t.description || "")}</td>
      <td class="num">${fmtNumber(t.videos)}</td>
      <td style="white-space:nowrap">
        <button class="link" data-act="rename">Umbenennen</button>
        <button class="link" data-act="desc">Beschreibung</button>
        <button class="link danger" data-act="delete">Löschen</button>
      </td>
    </tr>`).join("")
    : `<tr><td colspan="4" class="empty">${tags.length ? "Kein Tag passt zum Filter." : "Noch keine Tags vorhanden."}</td></tr>`;
}

async function load() {
  tags = await api("GET", "/api/tags");
  render();
}

async function rename(tag) {
  const name = await promptBox(`Tag „${tag.name}“ umbenennen`, tag.name);
  if (name === null || name.trim() === tag.name) return;
  try {
    await api("PATCH", `/api/tags/${tag.id}`, { name });
    toast("Tag umbenannt");
  } catch (e) {
    if (e.status !== 409 || !e.data.merge_target) throw e;
    const target = e.data.merge_target;
    const ok = await confirmBox("Tags zusammenführen?",
      `Der Tag „${target.name}“ existiert bereits.\n\nSollen „${tag.name}“ (${tag.videos} Videos) und „${target.name}“ ` +
      `zu „${target.name}“ zusammengeführt werden? „${tag.name}“ wird dabei gelöscht.`, "Zusammenführen");
    if (!ok) return;
    await api("PATCH", `/api/tags/${tag.id}`, { name, merge: true });
    toast("Tags zusammengeführt");
  }
}

async function editDescription(tag) {
  const desc = await promptBox(`Beschreibung für „${tag.name}“`, tag.description || "");
  if (desc === null) return;
  await api("PATCH", `/api/tags/${tag.id}`, { description: desc });
}

async function remove(tag) {
  const text = tag.videos
    ? `Der Tag ist ${tag.videos} Video${tag.videos === 1 ? "" : "s"} zugeordnet. Die Zuordnungen werden entfernt. ` +
      `Videos ohne weitere Tags gelten danach wieder als ungetaggt.`
    : "Der Tag ist keinem Video zugeordnet.";
  if (!(await confirmBox(`Tag „${tag.name}“ löschen?`, text, "Löschen", true))) return;
  await api("DELETE", `/api/tags/${tag.id}`);
  toast("Tag gelöscht");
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
    toast("Tag angelegt");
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
