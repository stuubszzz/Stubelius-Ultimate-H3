// Stubelius Ultimate H3 Director: RefMix, a whole cast in one file (stubelius_refmix.py).
//
// One file holds characters, their looks, locations and items, and a character's voice. The shots name them by
// label: @Mira, @Mira.office, @Cafe. The RefMix lane lists the files this video uses (timeline_data.refmix, a list
// of names) with a chip per label; a click on a chip puts the label into the shot you were typing in. Typing @ in a
// shot opens the same labels as a short list. The RefMix editor makes a file or changes one: entries it doesn't
// change are copied as they are (keep), so only new or changed pictures are encoded.
import { h, icon, clear, iconButton, button, label, menu, closeMenus, toast, seg, widgetValue } from "./stubelius_ui.js";
import { uploadFile, pickFiles, pickFile, dropTargetMany, dropTarget, isImageFile, isAudioFile } from "./stubelius_director_media.js";
import { fetchLibrary, libItem, popUp, flipUp, safeName, waitFor, characterStyles } from "./stubelius_director_characters.js";

const { api } = window.comfyAPI.api;
const MIX_MAKER = "stubelius_make_refmix";
const MAX_PICTURES = 24;                      // stubelius_refmods.MAX_PICTURES
const LABEL_OK = /^[A-Za-z][A-Za-z0-9_-]*$/;  // what stubelius_refmix.LABEL_RE can find in a shot
const ROLE_TEXT = { character: "Character", look: "Look", location: "Location", item: "Item" };
const ROLE_ORDER = { character: 0, look: 1, location: 2, item: 3 };

function shortName(name) {
  return String(name || "").split("/").pop();
}

// ------------------------------------------------------------------------------------------- the files

export function fetchMix(d, force = false) {
  if (d.refmixLib && !force) return Promise.resolve(d.refmixLib);
  if (d.refmixFetch && !force) return d.refmixFetch;
  d.refmixFetch = (async () => {
    try {
      const r = await api.fetchApi("/stubelius_ultimate_h3/refmix/list");
      d.refmixLib = r.ok ? await r.json() : { items: [], folder: "" };
    } catch (e) {
      d.refmixLib = { items: [], folder: "" };
    }
    d.refmixFetch = null;
    return d.refmixLib;
  })();
  return d.refmixFetch;
}

export function mixItem(d, name) {
  return (d.refmixLib?.items || []).find((x) => x.name === name) || null;
}

// an entry's first picture; the file's time keeps a re-made file from showing the old one
export function mixThumb(name, id, item = null) {
  return api.apiURL(`/stubelius_ultimate_h3/refmix/thumb?name=${encodeURIComponent(name)}&id=${encodeURIComponent(id)}`
    + (item?.mtime ? `&v=${Math.round(item.mtime)}` : ""));
}

// Every label of the RefMix files on this timeline: characters, then Name.look, then locations, then items. The
// same label in two files: the first file's wins (stubelius_refmix.Cast.lookup).
export function mixLabels(d) {
  const out = [], seen = new Set();
  for (const name of d.mixNames()) {
    const item = mixItem(d, name);
    for (const e of item?.entries || []) {
      let text = `@${e.label}`;
      if (e.role === "look") {
        const owner = (item.entries || []).find((x) => x.id === e.of);
        if (!owner) continue;
        text = `@${owner.label}.${e.label}`;
      }
      if (seen.has(text.toLowerCase())) continue;
      seen.add(text.toLowerCase());
      out.push({ text, entry: e, file: name, item });
    }
  }
  return out.sort((a, b) => ROLE_ORDER[a.entry.role] - ROLE_ORDER[b.entry.role]);
}

// ------------------------------------------------------------------------------------------- the lane

export function refmixHead(d) {
  const add = iconButton("plus", "Add a RefMix: a saved one, or make one", (e) => flipUp(e.currentTarget, menu(e.currentTarget, [
    { label: "Add a saved RefMix…", icon: "layers", onClick: () => openMixLibrary(d, add) },
    { label: "Make a RefMix…", icon: "sparkles", onClick: () => openMixEditor(d) },
  ])));
  add.classList.add("t-add");
  return h("div.t-headin", h("div.t-trk", h("span.sh3-ico.ac", icon("layers", 16)), "RefMix"), add);
}

export function buildRefmixLane(d, lane) {
  injectStyles();
  lane.classList.add("rx-lane");
  const names = d.mixNames();
  if (names.length && !d.refmixLib && !d.refmixFetch) fetchMix(d).then(() => d.refresh(["tl"]));
  if (!names.length) {
    lane.appendChild(h("div.t-hint", d.isReference
      ? "One file for the whole cast: characters, their looks, places and things, called by @label in the shots — + to add one or make one"
      : "One file for the whole cast, called by @label in the shots (First/Last Frame mode writes their descriptions) — + to add one or make one"));
    return;
  }
  for (const name of names) {
    const item = mixItem(d, name);
    lane.appendChild(h("button.rx-file", {
      type: "button", class: d.refmixLib && !item ? "missing" : null, title: `${name}: click to edit it or take it off this video`,
      onclick: (e) => filePopover(d, name, e.currentTarget),
    }, icon("layers", 15), h("b", shortName(name)),
    h("small", item ? `${item.entries.length} label${item.entries.length === 1 ? "" : "s"}` : d.refmixLib ? "not in the refmods folder" : "…")));
    if (!item) continue;
    for (const x of mixLabels(d).filter((l) => l.file === name)) lane.appendChild(labelChip(d, x));
  }
}

function labelChip(d, x) {
  const e = x.entry;
  return h("button.rx-chip", {
    type: "button", dataset: { label: x.text, role: e.role },
    title: `${x.text}: ${e.description || ROLE_TEXT[e.role]}. Click to put it into the shot you are typing in`,
    // a real click would take the focus (and the cursor) out of the shot being typed in
    onpointerdown: (ev) => ev.preventDefault(),
    onclick: () => insertLabel(d, x.text),
  },
  h("img", { src: mixThumb(x.file, e.id, x.item), draggable: false, alt: "" }),
  h("b", x.text), h("span.rx-role", { class: e.role }, ROLE_TEXT[e.role]),
  e.voice ? h("span.rx-voice", { title: "Has a voice: it speaks with it" }, icon("mic", 13)) : null);
}

function filePopover(d, name, anchor) {
  const item = mixItem(d, name);
  const counts = {};
  for (const e of item?.entries || []) counts[e.role] = (counts[e.role] || 0) + 1;
  const parts = ["character", "look", "location", "item"].filter((r) => counts[r])
    .map((r) => `${counts[r]} ${ROLE_TEXT[r].toLowerCase()}${counts[r] === 1 ? "" : "s"}`);
  popUp(anchor, h("div.t-charpop",
    h("div.t-charpop-h", h("span.t-char-ic", icon("layers", 22)),
      h("div", h("b", name), h("div.sh3-muted", item ? parts.join(" · ") || "empty" : "not in the refmods folder"))),
    h("div.sh3-muted.t-charpop-note", "Write its labels in the shots (type @ in a shot for the list). One look per character "
      + "in a chunk; a look change between two chunks starts a new shot there."),
    h("div.t-charpop-foot",
      item ? button("Edit…", "sparkles", "small", () => { closeMenus(); openMixEditor(d, name); }) : null,
      h("div.sh3-spacer"),
      button("Take it off this video", "trash", "small flat danger", () => { closeMenus(); d.removeRefmix(name); }))), 380);
}

export async function openMixLibrary(d, anchor) {
  const lib = await fetchMix(d, true);
  const list = h("div.t-lib-list");
  if (!(lib.items || []).length) {
    list.appendChild(h("div.sh3-muted.t-lib-empty", "No RefMix yet. Make one: characters, their looks, places and things in one file."));
  }
  for (const x of lib.items || []) {
    const used = d.mixNames().includes(x.name);
    const first = (x.entries || [])[0];
    list.appendChild(h("button.t-lib-item.rx-lib-item", { type: "button", class: used ? "used" : null, disabled: used || null,
      onclick: () => { closeMenus(); d.addRefmix(x.name); } },
    first ? h("img", { src: mixThumb(x.name, first.id, x), draggable: false }) : h("span.t-char-ic", icon("layers", 20)),
    h("div.t-lib-t", h("b", x.name), h("small", `${(x.entries || []).length} labels${used ? " · in this video" : ""}`),
      h("small.t-lib-d", (x.entries || []).map((e) => (e.role === "look" ? `.${e.label}` : `@${e.label}`)).join("  ")))));
  }
  popUp(anchor, h("div.t-lib", list, h("div.t-lib-foot", h("span.sh3-muted", lib.folder ? `Folder: ${lib.folder}` : ""),
    h("div.sh3-spacer"), iconButton("refresh", "Read the refmods folder again", async () => {
      await fetchMix(d, true);
      closeMenus();
      openMixLibrary(d, anchor);
    }), button("Make a RefMix…", "sparkles", "small", () => { closeMenus(); openMixEditor(d); }))), 460);
}

// ------------------------------------------------------------------------------------------- labels into the shots

function shotBox(d) {
  const s = d.lastShot;
  if (!s) return null;
  if (s.el?.isConnected) return s.el;
  if (d.sel !== s.k) return null;
  const el = d.insp?.querySelectorAll(".i-cut-text")[s.i] || null;      // the inspector was drawn again
  if (el) s.el = el;
  return el;
}

// Put text into a shot box at [from, to) as typed: the shot's own input handler saves it
function typeInto(ta, from, to, text) {
  const before = ta.value.slice(0, from), after = ta.value.slice(to);
  const pre = before && !/\s$/.test(before) ? " " : "";
  const post = /^[\s.,;:!?)"']/.test(after) ? "" : " ";
  ta.focus();
  ta.setRangeText(pre + text + post, from, to, "end");
  ta.__rxQuiet = true;
  ta.dispatchEvent(new Event("input", { bubbles: true }));
  ta.__rxQuiet = false;
}

export function insertLabel(d, text) {
  const ta = shotBox(d);
  if (ta) {
    const s = d.lastShot;
    const n = ta.value.length;
    const from = Math.min(n, document.activeElement === ta ? ta.selectionStart : s.start ?? n);
    const to = Math.min(n, Math.max(from, document.activeElement === ta ? ta.selectionEnd : s.end ?? from));
    typeInto(ta, from, to, text);
    s.start = s.end = ta.selectionStart;
    return true;
  }
  copyText(text);
  toast(d.root, `Copied ${text}: click into a shot and paste it`);
  return false;
}

function copyText(text) {
  try {
    navigator.clipboard?.writeText(text).catch(() => {});
  } catch (e) {
    // no clipboard here: the toast still says what to write
  }
}

// The @ list in a shot box: typing @ shows the labels of this video's RefMix files, filtered as you type;
// Enter, Tab or a click puts one in, Esc closes it.
const ac = { el: null, ta: null, items: [], active: 0, from: 0 };

function closeAc() {
  ac.el?.remove();
  ac.el = null;
  ac.ta = null;
}

export function attachLabels(d, ta, k, i) {
  injectStyles();
  const remember = () => {
    if (d.lastShot?.el === ta) { d.lastShot.start = ta.selectionStart; d.lastShot.end = ta.selectionEnd; }
  };
  ta.addEventListener("focus", () => { d.lastShot = { k, i, el: ta, start: ta.selectionStart, end: ta.selectionEnd }; });
  ta.addEventListener("blur", () => { remember(); if (ac.ta === ta) closeAc(); });
  ta.addEventListener("keyup", remember);
  ta.addEventListener("pointerup", () => { remember(); if (ac.ta === ta) closeAc(); });
  ta.addEventListener("input", () => {
    remember();
    if (!ta.__rxQuiet) showAc(d, ta);
  });
  ta.addEventListener("keydown", (e) => {
    if (ac.ta !== ta || !ac.el) return;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      ac.active = (ac.active + (e.key === "ArrowDown" ? 1 : -1) + ac.items.length) % ac.items.length;
      drawAc();
    } else if (e.key === "Enter" || e.key === "Tab") {
      pickAc(ac.active);
    } else if (e.key === "Escape") {
      closeAc();
    } else {
      return;
    }
    e.preventDefault();
    e.stopPropagation();
  });
}

function showAc(d, ta) {
  const caret = ta.selectionStart;
  const m = ta.selectionStart === ta.selectionEnd && ta.value.slice(0, caret).match(/(^|[^\w@.])@([A-Za-z][\w-]*(?:\.[\w-]*)?)?$/);
  if (!m || !d.mixNames().length) { if (ac.ta === ta) closeAc(); return; }
  if (!d.refmixLib) { fetchMix(d).then(() => { if (document.activeElement === ta) showAc(d, ta); }); return; }
  const q = (m[2] || "").toLowerCase();
  const all = mixLabels(d);
  const starts = all.filter((x) => x.text.slice(1).toLowerCase().startsWith(q));
  const inside = all.filter((x) => !starts.includes(x) && x.text.slice(1).toLowerCase().includes(q));
  const items = [...starts, ...inside].slice(0, 12);
  if (!items.length || (items.length === 1 && items[0].text.slice(1).toLowerCase() === q && /\s$/.test(ta.value.slice(caret, caret + 1)))) {
    if (ac.ta === ta) closeAc();
    return;
  }
  if (ac.ta !== ta) { closeAc(); ac.ta = ta; ac.active = 0; }
  ac.d = d;
  ac.items = items;
  ac.from = caret - (m[2] || "").length - 1;
  ac.active = Math.min(ac.active, items.length - 1);
  if (!ac.el) {
    const root = ta.closest(".sh3") || document.body;
    ac.el = h("div.rx-ac");
    root.appendChild(ac.el);
  }
  drawAc();
  const root = ac.el.parentElement;
  const a = ta.getBoundingClientRect(), r = root.getBoundingClientRect();
  const zoom = r.width / (root.offsetWidth || r.width) || 1;
  ac.el.style.left = `${Math.max(8, (a.left - r.left) / zoom)}px`;
  ac.el.style.top = `${(a.bottom - r.top) / zoom + 4}px`;
}

function drawAc() {
  if (!ac.el) return;
  clear(ac.el);
  ac.items.forEach((x, n) => {
    ac.el.appendChild(h("button.rx-ac-item", {
      type: "button", class: n === ac.active ? "on" : null,
      onpointerdown: (e) => e.preventDefault(),            // the shot box keeps the focus
      onclick: () => pickAc(n),
    }, h("img", { src: mixThumb(x.file, x.entry.id, x.item), draggable: false, alt: "" }), h("b", x.text),
    h("span.rx-role", { class: x.entry.role }, ROLE_TEXT[x.entry.role]),
    x.entry.voice ? h("span.rx-voice", icon("mic", 12)) : null,
    x.entry.description ? h("small", x.entry.description) : null));
  });
}

function pickAc(n) {
  const x = ac.items[n], ta = ac.ta;
  if (!x || !ta) return closeAc();
  const from = ac.from, to = ta.selectionStart;
  closeAc();
  typeInto(ta, from, to, x.text);
}

// ------------------------------------------------------------------------------------------- the editor

let uidN = 0;
const uid = () => `rx${++uidN}`;

function blankRow(role, parent = null) {
  return { uid: uid(), role, label: "", description: "", files: [], keep: null, saved: 0, voice: null, hadVoice: false,
    parent, defaultLook: "" };
}

// the rows of a saved RefMix: every entry kept as it is until its pictures are replaced
function rowsFrom(item) {
  const rows = [], byId = {};
  for (const e of item?.entries || []) {
    const r = { ...blankRow(e.role), label: e.label || "", description: e.description || "", keep: e.id,
      saved: e.pictures || 0, voice: e.voice ? "keep" : null, hadVoice: !!e.voice, defaultName: e.default_look || "" };
    if (e.role === "look") r.parent = byId[e.of]?.uid || null;
    byId[e.id] = r;
    rows.push(r);
  }
  for (const r of rows) {
    if (r.role !== "character" || !r.defaultName) continue;
    const look = rows.find((x) => x.role === "look" && x.parent === r.uid && x.label.toLowerCase() === r.defaultName.toLowerCase());
    r.defaultLook = look ? look.uid : "";
  }
  return rows;
}

function rowName(rows, r) {
  if (r.role !== "look") return `@${r.label || "…"}`;
  const owner = rows.find((x) => x.uid === r.parent);
  return `@${owner?.label || "…"}.${r.label || "…"}`;
}

// What's wrong with the rows, in words: [{uid, text}] (uid null: the file as a whole)
export function checkMix(rows, name) {
  const errors = [];
  const bad = (r, text) => errors.push({ uid: r ? r.uid : null, text });
  if (!String(name || "").trim()) bad(null, "Give the RefMix a name");
  if (!rows.length) bad(null, "Add a character, a location or an item");
  const top = new Set(), looks = new Set();
  for (const r of rows) {
    const label = r.label.trim();
    if (!label) bad(r, `A ${ROLE_TEXT[r.role].toLowerCase()} needs a label`);
    else if (!LABEL_OK.test(label)) bad(r, `${rowName(rows, r)}: a label starts with a letter and has only letters, digits, _ and -`);
    if (r.role === "look") {
      const owner = rows.find((x) => x.uid === r.parent && x.role === "character");
      if (!owner) bad(r, `Look ${label || "…"}: a look needs its character`);
      else if (!LABEL_OK.test(owner.label.trim())) bad(r, `${rowName(rows, r)}: a look needs its character to have a label`);
      const key = `${r.parent}|${label.toLowerCase()}`;
      if (label && looks.has(key)) bad(r, `${owner?.label || "A character"} has two looks called ${label}`);
      looks.add(key);
    } else if (label) {
      if (top.has(label.toLowerCase())) bad(r, `Two entries are called @${label} (capitals don't count)`);
      top.add(label.toLowerCase());
    }
    if (!r.keep && !r.files.length) bad(r, `${rowName(rows, r)} has no pictures`);
  }
  return errors;
}

// The Make a RefMix node's spec: a character, then its looks; then locations, then items. An entry whose pictures
// weren't replaced is copied from the saved file (keep) with its text as it is now. `uploaded`: File -> input path.
export function mixSpec(rows, savedName, uploaded = new Map()) {
  const entries = [];
  const one = (r) => {
    const e = { label: r.label.trim(), role: r.role, description: r.description.trim() };
    if (r.role === "look") e.of = rows.find((x) => x.uid === r.parent)?.label.trim() || "";
    if (r.role === "character") {
      const look = rows.find((x) => x.uid === r.defaultLook && x.role === "look" && x.parent === r.uid);
      if (look) e.default_look = look.label.trim();
    }
    const kept = !!(r.keep && savedName && !r.files.length);
    if (kept) e.keep = [savedName, r.keep];
    else e.pictures = r.files.map((f) => uploaded.get(f) || f.name);
    if (r.role === "character") {
      if (r.voice instanceof File) e.voice = uploaded.get(r.voice) || r.voice.name;
      else if (kept && r.hadVoice && r.voice !== "keep") e.voice = "";      // taken out
    }
    entries.push(e);
  };
  const chars = rows.filter((r) => r.role === "character");
  for (const c of chars) {
    one(c);
    rows.filter((r) => r.role === "look" && r.parent === c.uid).forEach(one);
  }
  rows.filter((r) => r.role === "look" && !chars.some((c) => c.uid === r.parent)).forEach(one);
  rows.filter((r) => r.role === "location").forEach(one);
  rows.filter((r) => r.role === "item").forEach(one);
  return { entries };
}

export async function openMixEditor(d, editName = null) {
  characterStyles();
  injectStyles();
  closeMenus();
  d.root.querySelector(".t-maker-wrap")?.remove();
  await Promise.all([fetchMix(d, !!editName), fetchLibrary(d)]);
  const saved = editName ? mixItem(d, editName) : null;
  const rows = rowsFrom(saved);
  let mp = 0.5;
  const name = h("input.sh3-input.rx-ed-name", { type: "text", placeholder: "e.g. my cast, or stories/harbour" });
  name.value = saved ? saved.name : "";
  const body = h("div.rx-ed-body");
  const status = h("div.t-maker-status");
  const make = button(saved ? "Save" : "Make", "sparkles", "cta rx-make", () => run());
  const close = () => wrap.remove();

  const recheck = () => {
    const errors = checkMix(rows, name.value);
    const target = safeName(name.value);
    const refmod = libItem(d, target);
    const other = target !== saved?.name && mixItem(d, target);
    if (refmod && name.value.trim()) errors.unshift({ uid: null, text: `A saved character (RefMod) is called ${target}: pick another name` });
    body.querySelectorAll(".rx-card").forEach((c) => c.classList.toggle("bad", errors.some((x) => x.uid === c.dataset.uid)));
    const lost = rows.some((r) => r.role === "character" && r.hadVoice && r.files.length && r.voice === "keep");
    if (errors.length) {
      status.className = "t-maker-status bad";
      status.textContent = errors[0].text + (errors.length > 1 ? ` (and ${errors.length - 1} more)` : "");
    } else if (other) {
      status.className = "t-maker-status warn";
      status.textContent = `A RefMix called ${target} is saved already: this replaces it`;
    } else if (lost) {
      status.className = "t-maker-status warn";
      status.textContent = "New pictures for a character drop its saved voice: choose the voice file again";
    } else {
      status.className = "t-maker-status";
      status.textContent = "";
    }
    make.querySelector("span").textContent = other ? "Replace" : saved && target === saved.name ? "Save" : "Make";
    make.disabled = errors.length > 0;
    return errors;
  };

  const draw = () => {
    clear(body);
    const chars = rows.filter((r) => r.role === "character");
    body.appendChild(section("Characters", "users", "Add a character", "rx-add-char", () => add(blankRow("character")),
      h("div.sh3-muted.rx-sec-hint", "Character pictures: the face and head, from a few angles, without a fixed outfit — the clothes come from the looks.")));
    for (const c of chars) {
      body.appendChild(card(c));
      for (const l of rows.filter((r) => r.role === "look" && r.parent === c.uid)) body.appendChild(card(l));
      const addLook = button(`Add a look for ${c.label.trim() || "this character"}`, "plus", "small flat rx-add-look",
        () => add(blankRow("look", c.uid), c));
      addLook.dataset.for = c.uid;
      body.appendChild(h("div.rx-looks-add", addLook));
    }
    const orphans = rows.filter((r) => r.role === "look" && !chars.some((c) => c.uid === r.parent));
    if (orphans.length) {
      body.appendChild(h("div.sh3-muted.rx-sec-hint", "Looks without a character: a look needs its character (delete these or make the character again)."));
      orphans.forEach((l) => body.appendChild(card(l)));
    }
    body.appendChild(section("Locations", "photo", "Add a location", "rx-add-loc", () => add(blankRow("location")),
      h("div.sh3-muted.rx-sec-hint", "One to three pictures of the place, wide enough to show the space, no people in focus.")));
    rows.filter((r) => r.role === "location").forEach((r) => body.appendChild(card(r)));
    body.appendChild(section("Items", "diamond", "Add an item", "rx-add-item", () => add(blankRow("item")),
      h("div.sh3-muted.rx-sec-hint", "One or two pictures of the object, plainly lit against a simple background.")));
    rows.filter((r) => r.role === "item").forEach((r) => body.appendChild(card(r)));
    recheck();
  };

  const add = (row, after = null) => {
    if (after) {
      const last = [...rows].reverse().find((r) => r === after || (r.role === "look" && r.parent === after.uid));
      rows.splice(rows.indexOf(last) + 1, 0, row);
    } else {
      rows.push(row);
    }
    draw();
    setTimeout(() => body.querySelector(`.rx-card[data-uid="${row.uid}"] .rx-label`)?.focus(), 0);
  };

  const remove = (row) => {
    for (let n = rows.length - 1; n >= 0; n--) {
      if (rows[n] === row || (row.role === "character" && rows[n].role === "look" && rows[n].parent === row.uid)) rows.splice(n, 1);
    }
    for (const r of rows) if (r.defaultLook === row.uid) r.defaultLook = "";
    draw();
  };

  function section(title, ic, addText, cls, onAdd, hint) {
    return h("div.rx-sec", h("div.rx-sec-h", icon(ic, 16), h("b", title), h("div.sh3-spacer"),
      button(addText, "plus", `small ${cls}`, onAdd)), hint);
  }

  function card(r) {
    const owner = r.role === "look" ? rows.find((x) => x.uid === r.parent) : null;
    const lab = h("input.sh3-input.rx-label", { type: "text", value: r.label, spellcheck: false,
      placeholder: r.role === "look" ? "office" : r.role === "character" ? "Mira" : r.role === "location" ? "Cafe" : "Umbrella" });
    lab.addEventListener("input", () => {
      r.label = lab.value;
      if (r.role === "character") {
        body.querySelectorAll(`[data-of="${r.uid}"]`).forEach((s) => { s.textContent = `@${r.label.trim() || "…"}.`; });
        body.querySelectorAll(`[data-for="${r.uid}"]`).forEach((b) => { b.querySelector("span").textContent = `Add a look for ${r.label.trim() || "this character"}`; });
      }
      recheck();
    });
    const desc = h("textarea.sh3-text.rx-desc", { rows: 1, placeholder: r.role === "character" ? "Who it is, in words: age, hair, face"
      : r.role === "look" ? "What they wear, in words" : r.role === "location" ? "The place, in words" : "The object, in words" });
    desc.value = r.description;
    desc.addEventListener("input", () => { r.description = desc.value; });
    const el = h("div.rx-card", { dataset: { uid: r.uid, role: r.role }, class: r.role === "look" ? "look" : null },
      h("div.rx-card-h",
        h("span.rx-at", r.role === "look" ? h("span", { dataset: { of: r.parent || "" } }, `@${owner?.label.trim() || "…"}.`) : "@"),
        lab, h("span.rx-role", { class: r.role }, ROLE_TEXT[r.role]),
        r.keep && !r.files.length ? h("span.sh3-muted.rx-kept", "kept as saved") : null,
        h("div.sh3-spacer"),
        iconButton("trash", r.role === "character" ? "Delete this character and its looks" : "Delete it", () => remove(r))),
      desc, pictures(r));
    el.querySelector(".rx-card-h .sh3-ibtn").classList.add("rx-del");
    if (r.role === "character") el.append(voiceRow(r), defaultRow(r));
    dropTargetMany(el, (list) => addPictures(r, list));
    return el;
  }

  const addPictures = (r, list) => {
    for (const f of list) if (isImageFile(f) && r.files.length < MAX_PICTURES) r.files.push(f);
    draw();
  };

  function pictures(r) {
    const box = h("div.rx-pics");
    if (r.keep && !r.files.length && saved) {
      box.appendChild(h("div.t-maker-th.rx-saved", h("img", { src: mixThumb(saved.name, r.keep, saved), draggable: false }),
        h("span.rx-count", String(r.saved))));
      box.appendChild(h("span.sh3-muted.rx-pics-t", `${r.saved} saved picture${r.saved === 1 ? "" : "s"}, copied as they are`));
      box.appendChild(button("Replace the pictures…", "upload", "small flat rx-pick", async () => addPictures(r, await pickFiles("image/*"))));
      return box;
    }
    r.files.forEach((f, n) => {
      f.__url = f.__url || URL.createObjectURL(f);
      box.appendChild(h("div.t-maker-th", h("img", { src: f.__url }),
        h("button.t-x", { type: "button", title: "Leave it out", onclick: () => { r.files.splice(n, 1); draw(); } }, icon("x", 12))));
    });
    box.appendChild(button(r.files.length ? "More…" : "Choose pictures…", "upload", "small rx-pick",
      async () => addPictures(r, await pickFiles("image/*"))));
    box.appendChild(h("span.sh3-muted.rx-pics-t", r.files.length
      ? `${r.files.length} picture${r.files.length === 1 ? "" : "s"}${r.keep ? ` (instead of the ${r.saved} saved)` : ""}`
      : r.role === "character" ? "or drop them here: 3 to 8 of the face and head" : "or drop them here"));
    if (r.keep && r.files.length) box.appendChild(button("Keep the saved ones", "x", "small flat", () => { r.files.length = 0; draw(); }));
    return box;
  }

  function voiceRow(r) {
    const row = h("div.rx-row.rx-voice-row", label("Voice"));
    if (r.voice instanceof File) {
      row.append(h("span.rx-vname", icon("mic", 14), r.voice.name),
        iconButton("x", "No voice", () => { r.voice = null; draw(); }));
    } else if (r.voice === "keep") {
      row.append(h("span.rx-vname", icon("mic", 14), r.files.length ? "the saved voice (dropped with new pictures)" : "the saved voice"),
        button("Another…", "upload", "small flat rx-voice-pick", async () => setVoice(r, await pickFile("audio/*"))),
        iconButton("x", "No voice", () => { r.voice = null; draw(); }));
    } else {
      row.append(button("Choose a voice file…", "upload", "small flat rx-voice-pick", async () => setVoice(r, await pickFile("audio/*"))),
        h("span.sh3-muted", "2 to 15 s of this character talking, nothing else (optional)"));
    }
    row.querySelectorAll(".sh3-ibtn").forEach((b) => b.classList.add("rx-voice-x"));
    dropTarget(row, (f) => setVoice(r, f));
    return row;
  }

  const setVoice = (r, f) => {
    if (f && isAudioFile(f)) { r.voice = f; draw(); }
  };

  function defaultRow(r) {
    const sel = h("select.sh3-select.rx-default");
    const fill = () => {
      clear(sel);
      sel.appendChild(h("option", { value: "", text: "none: its own pictures only" }));
      for (const l of rows.filter((x) => x.role === "look" && x.parent === r.uid)) {
        sel.appendChild(h("option", { value: l.uid, text: l.label.trim() || "(no label yet)", selected: l.uid === r.defaultLook }));
      }
      sel.value = r.defaultLook || "";
    };
    fill();
    sel.addEventListener("pointerdown", fill);
    sel.addEventListener("focus", fill);
    sel.addEventListener("change", () => { r.defaultLook = sel.value; });
    return h("div.rx-row", label("Default look"), sel, h("span.sh3-muted", "what @Name wears without a .look"));
  }

  name.addEventListener("input", recheck);
  const panel = h("div.t-maker.rx-ed",
    h("div.t-maker-h", h("div.sh3-h2", saved ? `Edit ${saved.name}` : "Make a RefMix"), h("div.sh3-spacer"), iconButton("x", "Close", close)),
    h("div.rx-hints",
      h("div", "One file for the whole cast. In the shots write ", h("b", "@Mira"), ", ", h("b", "@Mira.office"), " (Mira in that look) or ",
        h("b", "@Cafe"), "."),
      h("div", "One look per character in a chunk. A look change between two parts starts a new shot."),
      h("div.sh3-muted", d.isReference ? "Reference mode: each label gets real picture slots, and a character's voice is its own."
        : "First/Last Frame mode: the shots get each label's description in words; the pictures hold the likeness.")),
    h("div.t-maker-row", label("Name"), name),
    h("div.t-maker-row", label("Size"), seg([[0.5, "0.5 MP · lighter"], [1.0, "1 MP · more detail"]], mp, (v) => { mp = v; })),
    body,
    h("div.t-maker-foot", status, h("div.sh3-spacer"), button("Cancel", null, "ghost", close), make));
  const wrap = h("div.t-maker-wrap", { onclick: (e) => { if (e.target === wrap) close(); } }, panel);
  d.root.appendChild(wrap);
  if (!saved) rows.push(blankRow("character"));
  draw();
  d.mixEditor = { rows, panel, check: () => checkMix(rows, name.value), spec: () => mixSpec(rows, saved?.name || null) };

  async function run() {
    if (recheck().length) return;
    make.disabled = true;
    status.className = "t-maker-status busy";
    try {
      status.textContent = "Uploading the pictures…";
      const uploaded = new Map();
      for (const r of rows) {
        for (const f of r.files) if (!uploaded.has(f)) uploaded.set(f, (await uploadFile(f)).file);
        if (r.voice instanceof File && !uploaded.has(r.voice)) uploaded.set(r.voice, (await uploadFile(r.voice)).file);
      }
      const vae = widgetValue(d.modelsNode(), "video_vae");
      if (!vae) throw new Error("no Models node with a video VAE");
      const spec = mixSpec(rows, saved?.name || null, uploaded);
      const prompt = { [MIX_MAKER]: { class_type: "StubeliusH3RefMixMaker", inputs: {
        video_vae: vae, spec: JSON.stringify(spec), name: name.value.trim(), megapixels: mp } } };
      const q = await (await api.fetchApi("/queue")).json().catch(() => ({}));
      const busy = (q.queue_running || []).length + (q.queue_pending || []).length;
      status.textContent = busy ? "Making… (after the render in progress)" : "Making…";
      const res = await api.fetchApi("/prompt", { method: "POST", body: JSON.stringify({ prompt, client_id: api.clientId }) });
      const answer = await res.json();
      if (!res.ok || !answer.prompt_id) throw new Error(answer?.error?.message || `the queue said ${res.status}`);
      const info = await waitFor(answer.prompt_id, "stubelius_refmix");
      await fetchMix(d, true);
      const names = d.mixNames();
      if (names.includes(info.name)) {               // re-made one the video has: its chunks change
        d.touchAll();
        d.refresh(["tl"]);
      } else if (saved && names.includes(saved.name)) {
        d.replaceRefmix(saved.name, info.name);       // saved under a new name: the video follows it
      } else {
        d.addRefmix(info.name);
      }
      close();
      toast(d.root, `${info.name}: ${(info.entries || []).length} labels. On this video's RefMix lane`);
    } catch (e) {
      status.className = "t-maker-status bad";
      status.textContent = "Couldn't make it: " + (e?.message || e);
      make.disabled = false;
    }
  }
}

let styled = false;
function injectStyles() {
  if (styled) return;
  styled = true;
  document.head.appendChild(h("style", { id: "stubelius-uh3-refmix", text: `
.sh3-d .t-area.mix,.sh3-d .t-head.mix{height:60px;border-top:1px solid var(--stroke)}
.sh3-d .rx-lane{display:flex;align-items:center;gap:6px;overflow-x:auto;overflow-y:hidden;scrollbar-width:thin}
.sh3-d .rx-file{display:flex;align-items:center;gap:7px;height:40px;padding:0 10px;border-radius:11px;background:var(--glass2);
  border:1px solid var(--stroke);color:var(--text);flex:none;margin-right:2px}
.sh3-d .rx-file b{font-size:12.5px;white-space:nowrap}
.sh3-d .rx-file small{font-size:11px;color:var(--text3);white-space:nowrap}
.sh3-d .rx-file:hover{border-color:rgba(var(--ac),.55)}
.sh3-d .rx-file.missing{border-color:rgba(var(--bad),.6)}
.sh3-d .rx-chip{display:flex;align-items:center;gap:6px;height:36px;padding:3px 9px 3px 3px;border-radius:10px;background:var(--glass);
  border:1px solid var(--stroke);color:var(--text);flex:none;cursor:pointer}
.sh3-d .rx-chip:hover{border-color:rgba(var(--ac),.55)}
.sh3-d .rx-chip img{width:28px;height:28px;border-radius:7px;object-fit:cover;flex:none;background:var(--glass2)}
.sh3-d .rx-chip b{font-size:12.5px;font-weight:600;white-space:nowrap}
.sh3 .rx-role{font-family:var(--fh);font-size:10.5px;letter-spacing:.02em;padding:1px 6px;border-radius:999px;flex:none;
  background:rgba(var(--ac),.16);color:rgb(var(--ac))}
.sh3 .rx-role.look{background:rgba(var(--k),.16);color:rgb(var(--k))}
.sh3 .rx-role.location,.sh3 .rx-role.item{background:var(--glass2);color:var(--text2)}
.sh3 .rx-voice{display:inline-flex;color:rgb(var(--ac));flex:none}
.sh3 .rx-ac{position:absolute;z-index:80;min-width:260px;max-width:420px;max-height:300px;overflow:auto;padding:5px;border-radius:12px;
  background:var(--menu);border:1px solid var(--stroke2);box-shadow:var(--shadow);display:flex;flex-direction:column;gap:2px}
.sh3 .rx-ac-item{display:grid;grid-template-columns:24px auto auto auto 1fr;align-items:center;gap:7px;padding:4px 7px;border-radius:8px;
  background:none;border:0;color:var(--text);text-align:left;cursor:pointer}
.sh3 .rx-ac-item img{width:24px;height:24px;border-radius:6px;object-fit:cover}
.sh3 .rx-ac-item b{font-size:12.5px;white-space:nowrap}
.sh3 .rx-ac-item small{font-size:11px;color:var(--text3);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0}
.sh3 .rx-ac-item.on,.sh3 .rx-ac-item:hover{background:rgba(var(--ac),.14)}
.sh3 .rx-ed{width:760px;max-height:calc(100% - 40px);overflow:auto}
.sh3 .rx-ed .t-maker-foot{position:sticky;bottom:-22px;margin:0 -22px -22px;padding:12px 22px 16px;background:var(--menu);
  border-top:1px solid var(--stroke);z-index:2}
.sh3 .rx-hints{display:flex;flex-direction:column;gap:4px;font-size:12.5px;color:var(--text2);background:var(--well);border-radius:12px;padding:10px 12px}
.sh3 .rx-ed-body{display:flex;flex-direction:column;gap:8px}
.sh3 .rx-sec{display:flex;flex-direction:column;gap:4px;margin-top:6px}
.sh3 .rx-sec-h{display:flex;align-items:center;gap:8px;color:var(--text2)}
.sh3 .rx-sec-hint{font-size:11.5px}
.sh3 .rx-card{display:flex;flex-direction:column;gap:7px;padding:10px 12px;border-radius:14px;background:var(--glass);border:1px solid var(--stroke)}
.sh3 .rx-card.look{margin-left:28px}
.sh3 .rx-card.bad{border-color:rgba(var(--bad),.6)}
.sh3 .rx-card.over{border-color:rgb(var(--ac));background:rgba(var(--ac),.08)}
.sh3 .rx-card-h{display:flex;align-items:center;gap:6px}
.sh3 .rx-at{font-family:var(--fh);color:var(--text3);font-size:13px;white-space:nowrap}
.sh3 .rx-label{width:170px}
.sh3 .rx-kept{font-size:11px}
.sh3 .rx-desc{resize:vertical;min-height:30px}
.sh3 .rx-pics{display:flex;flex-wrap:wrap;align-items:center;gap:8px}
.sh3 .rx-pics .t-maker-th,.sh3 .rx-pics .t-maker-th img{width:48px;height:48px}
.sh3 .rx-pics-t{font-size:11.5px}
.sh3 .rx-saved{position:relative}
.sh3 .rx-count{position:absolute;right:-6px;bottom:-6px;min-width:20px;height:20px;padding:0 5px;border-radius:10px;display:grid;place-items:center;
  font-family:var(--fh);font-size:11px;background:var(--menu);border:1px solid var(--stroke2);color:var(--text2)}
.sh3 .rx-row{display:flex;align-items:center;gap:10px;font-size:12px}
.sh3 .rx-row .sh3-lbl{width:84px;flex:none}
.sh3 .rx-row.over{outline:1.5px dashed rgba(var(--ac),.6);border-radius:8px}
.sh3 .rx-vname{display:inline-flex;align-items:center;gap:6px;color:var(--text2)}
.sh3 .rx-looks-add{margin-left:28px}
` }));
}
