// Keyboard shortcuts: the key map lives in the show file (Setup edits it); this file listens and acts.
import { store, cmd } from "./api.js";
import { h, toast, failure, promptDialog, customDialog } from "./ui.js";

const isMac = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);
const NAMES = { Space: "Space", Backspace: "Backspace", ArrowUp: "↑", ArrowDown: "↓", ArrowLeft: "←", ArrowRight: "→", Enter: "Return" };

export const capture = { on: false };

export function prettyKey(combo) {
  const parts = combo.split("+");
  const key = parts.pop();
  const mods = parts.map((m) => (m === "Mod" ? (isMac ? "⌘" : "Ctrl") : m === "Shift" ? (isMac ? "⇧" : "Shift") : isMac ? "⌥" : "Alt"));
  const k = NAMES[key] || (key.length === 1 ? key.toUpperCase() : key);
  return isMac ? [...mods, k].join("") : [...mods, k].join("+");
}

export const keymap = () => (store.state && store.state.settings.shortcuts) || {};
export const actionLabel = (id) => ((store.state && store.state.shortcut_actions) || []).find((a) => a.id === id)?.label || id;

/** A small key cap shown next to a button. It follows the saved map, so remapping updates it. */
export function kbd(action) {
  const k = h("kbd", { class: "kbd", "data-kbd": action, "aria-hidden": "true" }, keymap()[action] ? prettyKey(keymap()[action]) : "");
  return k;
}
export function refreshKbd() {
  const map = keymap();
  for (const k of document.querySelectorAll("kbd[data-kbd]")) {
    const combo = map[k.dataset.kbd];
    k.textContent = combo ? prettyKey(combo) : "";
    k.hidden = !combo;
  }
}

/** The combo for a key event, in the same words the server stores, e.g. "Mod+s", "ArrowUp", "?". */
export function eventCombo(e) {
  let key = e.key;
  if (key === " ") key = "Space";
  if (["Shift", "Control", "Alt", "Meta", "Dead", "CapsLock"].includes(key)) return null;
  if (e.altKey && /^Key[A-Z]$/.test(e.code)) key = e.code.slice(3);
  if (e.altKey && /^Digit\d$/.test(e.code)) key = e.code.slice(5);
  if (key.length === 1) key = key.toLowerCase();
  let out = "";
  if (e.metaKey || e.ctrlKey) out += "Mod+";
  if (e.altKey) out += "Alt+";
  if (e.shiftKey && (key.length > 1 || /[a-z0-9]/.test(key))) out += "Shift+";
  return out + key;
}

function typing(t) {
  if (!t || !t.tagName) return false;
  if (t.isContentEditable || t.tagName === "TEXTAREA" || t.tagName === "SELECT") return true;
  return t.tagName === "INPUT" && !["range", "checkbox", "radio", "button", "color"].includes(t.type);
}

const round1 = (v) => Math.round(v * 10) / 10;
let flashUntil = 0;
let swallowKeyup = null;

const ACTIONS = {
  go: () => cmd("seq.go", {}).catch(failure),
  back: () => cmd("seq.back", {}).catch(failure),
  blackout: () => cmd("blackout", {}).catch(failure),
  release: () => Promise.all([cmd("release", {}), cmd("fader.release_all", {})]).then(() => toast("Hand edits released.")).catch(failure),
  stop_effect: () => (store.live && store.live.effect.active ? cmd("effect.stop", {}).catch(failure) : toast("No effect is running.")),
  trans_down() { stepTransition(-1); },
  trans_up() { stepTransition(1); },
  master_up() { stepMaster(5); },
  master_down() { stepMaster(-5); },
  tap: () => cmd("tempo.tap", {}).then(() => toast("Tap")).catch(failure),
  async save_look() {
    const name = await promptDialog({ title: "Save current as a look", label: "Name", confirmText: "Save look" });
    if (!name) return;
    try { await cmd("look.save", { name }); toast(`Saved “${name}”.`); } catch (e) { failure(e); }
  },
  help: () => showHelp(),
  flash() {
    flashUntil = performance.now() + 1800;
    const names = store.state.groups.slice(0, 3).map((g, i) => `${i + 1} ${g.name}`).join(", ");
    toast(`Flash which group? ${names}`);
  },
};

function stepTransition(dir) {
  const cur = store.live.fades.transition;
  const step = dir > 0 ? (cur >= 10 ? 2 : cur >= 5 ? 1 : 0.5) : (cur > 10 ? 2 : cur > 5 ? 1 : 0.5);
  const next = Math.max(0, Math.min(store.state.max_transition, round1(cur + dir * step)));
  cmd("fade.set", { transition: next }).then(() => toast(`Transition ${next === 0 ? "snap" : next + " s"}`)).catch(failure);
}
function stepMaster(delta) {
  const cur = Math.round(store.live.master * 100);
  const next = Math.max(0, Math.min(100, (delta > 0 ? Math.floor(cur / 5) * 5 : Math.ceil(cur / 5) * 5) + delta));
  cmd("master", { value: next / 100 }).then(() => toast(`Master ${next}%`)).catch(failure);
}

function comboToAction() {
  const m = {};
  for (const [action, combo] of Object.entries(keymap())) m[combo.toLowerCase()] = action;
  return m;
}

function onKeyDown(e) {
  if (capture.on || e.defaultPrevented || e.isComposing || e.repeat && e.key !== "ArrowUp" && e.key !== "ArrowDown") return;
  if (!store.state || !store.live) return;
  if (typing(e.target) || document.querySelector("dialog[open]")) return;
  const combo = eventCombo(e);
  if (!combo) return;
  // A range slider owns its own arrow keys.
  if (e.target.tagName === "INPUT" && e.target.type === "range" && /^Arrow|^Home$|^End$/.test(e.key)) return;

  if (performance.now() < flashUntil && /^[1-3]$/.test(combo)) {
    e.preventDefault();
    flashUntil = 0;
    const g = store.state.groups[Number(combo) - 1];
    if (g) cmd("setup.flash", { id: g.id }).then(() => toast(`Flashing ${g.name}`)).catch(failure);
    return;
  }
  flashUntil = 0;

  const map = comboToAction();
  let action = map[combo.toLowerCase()];
  if (!action && combo === "Shift+Space") action = "back";
  if (!action) return;
  e.preventDefault();
  if (e.key === " ") swallowKeyup = true;
  if (action.startsWith("look")) {
    const look = store.state.looks[Number(action.slice(4)) - 1];
    if (look) cmd("look.recall", { id: look.id }).catch(failure);
    else toast(`There is no look ${action.slice(4)} yet.`);
    return;
  }
  const fn = ACTIONS[action];
  if (fn) fn();
}

export function startShortcuts() {
  window.addEventListener("keydown", onKeyDown);
  // A focused button would also "click" on Space release, which would fire a second GO.
  window.addEventListener("keyup", (e) => { if (swallowKeyup && e.key === " ") { swallowKeyup = null; e.preventDefault(); } });
}

export function showHelp() {
  return customDialog((close) => {
    const map = keymap();
    const rows = [];
    const add = (label, keys) => rows.push(h("div", { class: "help-row" }, h("span", null, label), h("span", { class: "keys" }, keys)));
    const key = (a) => h("kbd", { class: "kbd big" }, prettyKey(map[a]));
    add("GO to the next run sheet step", [key("go")]);
    add("Back one step", [key("back"), h("kbd", { class: "kbd big" }, isMac ? "⇧Space" : "Shift+Space")]);
    add("Blackout on or off", [key("blackout")]);
    add("Bring up look 1 to 9 (in Looks order)", [key("look1"), "…", key("look9")]);
    add("Release hand edits and faders", [key("release")]);
    add("Stop the effect", [key("stop_effect")]);
    add("Flash a group (then 1, 2 or 3)", [key("flash"), h("kbd", { class: "kbd big" }, "1-3")]);
    add("Shorter or longer transition", [key("trans_down"), key("trans_up")]);
    add("Master down or up 5%", [key("master_down"), key("master_up")]);
    add("Tap tempo", [key("tap")]);
    add("Save current as a look", [key("save_look")]);
    add("Show this list", [key("help")]);
    return h("form", { class: "help", onsubmit: (e) => { e.preventDefault(); close(); } },
      h("h2", null, "Keyboard shortcuts"), h("div", { class: "help-list" }, rows),
      h("p", { class: "hint" }, "Shortcuts are ignored while you type in a box. Change any of them in Setup."),
      h("div", { class: "actions" }, h("a", { class: "btn", href: "#/setup", onclick: () => close() }, "Change in Setup"), h("button", { class: "btn primary", type: "submit" }, "Done")));
  });
}
