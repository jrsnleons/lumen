// Modal sheets: unlock, start strobe, record to Live, save group, keyboard shortcuts.
import { cmd, setToken, store } from "./api.js";
import { h, sheet, segmented, field, keycap, prettyKey, toast, failure } from "./ui.js";
import { S, keysFor, mainCuelist } from "./data.js";

export function confirmStrobe() {
  return new Promise((resolve) => {
    let done = false;
    const finish = (v) => { if (!done) { done = true; resolve(v); } };
    const s = sheet({
      title: "Start strobe?",
      body: h("p", null, "Strobe can trigger seizures in people with photosensitive epilepsy. Lumen limits it to 10 flashes a second. Check with the service leader first."),
      actions: [{ label: "Cancel", onClick: () => finish(false) }, { label: "Start strobe", kind: "danger", onClick: () => finish(true) }],
    });
    s.el.addEventListener("keydown", (e) => { if (e.key === "Escape") finish(false); });
    s.el.parentElement.addEventListener("pointerdown", (e) => { if (e.target === s.el.parentElement) finish(false); });
  });
}

/** Run a command; if it contains strobe, ask first and pass the confirm flag. */
export async function withStrobe(name, args, isStrobe) {
  if (isStrobe && !(await confirmStrobe())) return null;
  return cmd(name, isStrobe ? { ...args, confirm_strobe: true } : args);
}

export function unlockSheet(after) {
  let pin = "";
  const dots = h("div", { class: "pin-dots", "aria-live": "polite" }, [0, 1, 2, 3].map(() => h("i")));
  const msg = h("p", { class: "small", role: "alert" });
  const paint = () => [...dots.children].forEach((d, i) => d.classList.toggle("on", i < pin.length));
  const submit = async () => {
    try {
      const r = await cmd("mode.unlock", { pin });
      setToken(r.token); after && after();
      s.close();
    } catch (e) { msg.textContent = e.message; pin = ""; paint(); }
  };
  const press = (d) => { if (pin.length < 4) { pin += d; paint(); if (pin.length === 4) submit(); } };
  const keys = ["1", "2", "3", "4", "5", "6", "7", "8", "9"].map((d) => h("button", { type: "button", class: "btn", onclick: () => press(d), "aria-label": d }, d));
  keys.push(h("button", { type: "button", class: "btn quiet", onclick: () => { pin = pin.slice(0, -1); paint(); }, "aria-label": "Delete last digit" }, "⌫"));
  keys.push(h("button", { type: "button", class: "btn", onclick: () => press("0"), "aria-label": "0" }, "0"));
  const body = h("div", { class: "stack" }, h("p", null, "Enter the 4-digit PIN, or hold the lock button for 2 seconds."), dots, h("div", { class: "keypad" }, keys), msg);
  const s = sheet({ title: "Unlock Operator mode", body, width: 420, actions: [{ label: "Cancel" }] });
  s.el.addEventListener("keydown", (e) => { if (/^\d$/.test(e.key)) { press(e.key); e.stopPropagation(); } if (e.key === "Backspace") { pin = pin.slice(0, -1); paint(); e.stopPropagation(); } });
  return s;
}

export function recordSheet(page) {
  const st = S();
  const cl = mainCuelist();
  let which = "changed", target = "live", priority = "normal", slot = "", pageId = page || st.pages[0].id;
  const name = h("input", { class: "input", type: "text", placeholder: "Auto name from what you recorded", maxlength: 40, "aria-label": "Name", autofocus: true });
  const pageSel = h("select", { class: "input", "aria-label": "Page", onchange: () => { pageId = pageSel.value; fillSlots(); } }, st.pages.map((p) => h("option", { value: p.id, selected: p.id === pageId }, p.name)));
  const slotSel = h("select", { class: "input", "aria-label": "Slot", onchange: () => (slot = slotSel.value) });
  function fillSlots() {
    const p = st.pages.find((x) => x.id === pageId);
    slotSel.replaceChildren(h("option", { value: "" }, "Next free slot"), ...p.slots.map((b, i) => h("option", { value: i, disabled: !!b }, `${Math.floor(i / 8) + 1}.${(i % 8) + 1}${b ? " (" + b.name + ")" : ""}`)));
    slot = "";
  }
  fillSlots();
  const fade = h("input", { class: "input num", type: "number", min: 0, max: 60, step: 0.5, placeholder: "Global", "aria-label": "Fade seconds" });
  const tgt = segmented({ label: "Record to", value: "live", options: [{ value: "live", label: "Live button" }, { value: "cue", label: `Cue in ${cl.name}` }], onSelect: (v) => { target = v; liveOnly.hidden = v !== "live"; } });
  const liveOnly = h("div", { class: "stack" }, h("div", { class: "row" }, field("Page", pageSel), field("Slot", slotSel)),
    h("div", { class: "row" }, field("Priority", h("select", { class: "input", "aria-label": "Priority", onchange: (e) => (priority = e.target.value) }, [["base", "Base"], ["normal", "Normal"], ["high", "High"]].map(([v, l]) => h("option", { value: v, selected: v === "normal" }, l)))), field("Fade in (s)", fade)));
  const body = h("div", { class: "stack" }, field("Name", name),
    field("Record", segmented({ label: "What to record", value: "changed", options: [{ value: "changed", label: "Changed values only" }, { value: "selected", label: "Everything selected" }], onSelect: (v) => (which = v) })),
    field("Into", tgt), liveOnly);
  return sheet({ title: "Record to Live", body, actions: [{ label: "Cancel" }, { label: "Record", kind: "go", onClick: async () => {
    try {
      const r = await cmd("record", { which, name: name.value, priority, fade: fade.value === "" ? null : Number(fade.value),
        target: target === "cue" ? { type: "cue", cuelist: cl.id } : { type: "live", page: pageId, slot: slot === "" ? null : Number(slot) } });
      toast(target === "cue" ? "Recorded as a new cue." : "Recorded. It is running now.");
      return r;
    } catch (e) { failure(e); return false; }
  } }] });
}

/** Record to the next free slot on the current page without asking (the Cmd+R shortcut). */
export async function quickRecord(page) {
  try { await cmd("record", { which: "changed", target: { type: "live", page } }); toast("Recorded to the next free slot."); } catch (e) { failure(e); }
}

export function saveGroupSheet() {
  const name = h("input", { class: "input", type: "text", maxlength: 30, "aria-label": "Group name", autofocus: true, placeholder: "e.g. Pastor's side" });
  return sheet({ title: "Save group", body: field("Name", name, "Saves the lights you have selected. A light can be in many groups."),
    actions: [{ label: "Cancel" }, { label: "Save group", kind: "go", onClick: async () => { try { await cmd("group.save", { name: name.value }); } catch (e) { failure(e); return false; } } }] });
}

export function shortcutsOverlay() {
  const groups = {};
  for (const a of S().key_actions) (groups[a.group] ||= []).push(a);
  const body = h("div", { class: "shortcut-grid" }, Object.entries(groups).map(([g, list]) => h("dl", null, h("dt", null, g),
    list.map((a) => h("dd", null, h("span", null, a.label), h("span", null, keysFor(a.id).map((k) => keycap(prettyKey(k))))))))
  );
  return sheet({ title: "Keyboard shortcuts", body: h("div", { class: "stack" }, body, h("p", { class: "small" }, "Change keys in Setup, Keyboard. Press ? or Esc to close.")),
    width: 960, actions: [{ label: "Close" }] });
}
