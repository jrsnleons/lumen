// Keyboard map (design spec section 7) bound with tinykeys. Volunteer mode only gets a handful of keys.
import { tinykeys } from "../vendor/tinykeys.js";
import { cmd, store } from "./api.js";
import { failure, closeTopSheet, sheetOpen, toast } from "./ui.js";
import { S, L, keysFor, isOperator, allButtons } from "./data.js";
import { recordSheet, quickRecord, saveGroupSheet, shortcutsOverlay, withStrobe } from "./sheets.js";
import { lock } from "./shell.js";

export const ctx = { route: "quick", page: "sunday", go: () => {}, setPage: () => {} };
const CHIPS = [0, 0.5, 1, 2, 5];
const VOLUNTEER_KEYS = new Set(["go", "back", "blackout", "master_up", "master_down", ...[1, 2, 3, 4, 5, 6, 7, 8].flatMap((i) => ["btn" + i, "btn_r2_" + i])]);
let off = null, helpSheet = null;

const run = (p) => p.catch(failure);
function pressSlot(i) {
  const page = S().pages.find((p) => p.id === ctx.page) || S().pages[0];
  const b = page.slots[i];
  if (!b) return;
  if (!isOperator() && !b.volunteer) return;
  const strobe = b.effects.some((f) => f.template === "strobe");
  if (b.momentary) return;
  run(strobe && !L().pbs[b.id] ? withStrobe("live.press", { id: b.id }, true) : cmd("live.press", { id: b.id }));
}
function step(dir) {
  const cur = L().tr.transition;
  let i = CHIPS.findIndex((c) => c >= cur);
  if (i < 0) i = CHIPS.length - 1;
  const n = CHIPS[Math.max(0, Math.min(CHIPS.length - 1, i + dir))];
  run(cmd("transition", { transition: n }));
}
const master = (v) => run(cmd("master", { value: Math.max(0, Math.min(1, v)) }));

const ACTIONS = {
  go: () => run(cmd("cue.go")), back: () => run(cmd("cue.back")), pause: () => run(cmd("cue.pause")),
  blackout: () => run(cmd("blackout")),
  master_up: () => master(L().master + 0.05), master_down: () => master(L().master - 0.05), master_full: () => master(1),
  trans_down: () => step(-1), trans_up: () => step(1),
  freeze: () => run(cmd("freeze")), blind: () => run(cmd("blind")),
  release_all: () => run(cmd("release_all")),
  select_all: () => run(cmd("select.all")), next_fixture: () => run(cmd("select.step", { delta: 1 })), prev_fixture: () => run(cmd("select.step", { delta: -1 })),
  highlight: () => run(cmd("highlight")), clear: () => run(cmd("prog.clear")), clear_all: () => run(cmd("prog.clear_all")),
  record: () => recordSheet(ctx.page), record_next: () => quickRecord(ctx.page),
  update_cue: () => run(cmd("update_cue").then(() => toast("Cue updated."))),
  save_group: () => saveGroupSheet(), undo: () => run(cmd("prog.undo")),
  tap: () => run(cmd("tempo.tap")), resync: () => run(cmd("tempo.resync")),
  speed_half: () => run(cmd("speed", { a: L().speed_a / 2 })), speed_double: () => run(cmd("speed", { a: L().speed_a * 2 })),
  lock: () => lock(), save: () => run(cmd("show.save").then(() => toast("Show saved."))),
  help: () => { if (sheetOpen()) closeTopSheet(); else helpSheet = shortcutsOverlay(); },
};
for (let i = 1; i <= 8; i++) {
  ACTIONS["btn" + i] = () => pressSlot(i - 1);
  ACTIONS["btn_r2_" + i] = () => pressSlot(7 + i);
  ACTIONS["exec" + i] = () => run(cmd("exec.press", { slot: i - 1 }));
  ACTIONS["ws" + i] = () => ctx.go(["quick", "live", "program", "effects", "cues", "faders", "follow", "setup"][i - 1]);
}
for (let i = 1; i <= 3; i++) ACTIONS["page" + i] = () => { const p = S().pages[i - 1]; if (p) ctx.setPage(p.id); };

const swallow = new Set();
export function bindKeys() {
  if (off) off();
  const map = {};
  const operator = isOperator();
  const add = (binding, fn, action) => {
    map[binding] = (e) => { e.preventDefault(); if (e.code === "Space") swallow.add("Space"); fn(e); };
  };
  for (const a of S().key_actions) {
    if (!operator && !VOLUNTEER_KEYS.has(a.id)) continue;
    const fn = ACTIONS[a.id];
    if (!fn) continue;
    for (const k of keysFor(a.id)) add(k, fn, a.id);
  }
  if (operator) {
    for (let i = 1; i <= 8; i++) {
      map[`Shift+F${i}`] = (e) => { e.preventDefault(); if (!e.repeat) run(cmd("exec.flash", { slot: i - 1, on: true })); };
      map[`Alt+F${i}`] = (e) => { e.preventDefault(); run(cmd("exec.release", { slot: i - 1 })); };
    }
    for (let i = 1; i <= 9; i++) map[`g ${i}`] = (e) => { const g = S().groups[i - 1]; if (g) run(cmd("select.group", { id: g.id })); };
    map["Escape"] = () => { if (!closeTopSheet()) run(cmd("select.clear")); };
  } else {
    map["Escape"] = () => closeTopSheet();
  }
  off = tinykeys(window, map);
}
window.addEventListener("keyup", (e) => {
  if (swallow.has(e.code)) { swallow.delete(e.code); e.preventDefault(); }
  if (/^F[1-8]$/.test(e.key) && e.shiftKey === false && isOperator()) { /* flash end below */ }
  const m = /^F([1-8])$/.exec(e.code);
  if (m && isOperator()) run(cmd("exec.flash", { slot: Number(m[1]) - 1, on: false }));
});
