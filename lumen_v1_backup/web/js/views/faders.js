import { store, cmd, cmdThrottled, on } from "../api.js";
import { h, switchEl, failure, fmtPct, toast } from "../ui.js";

/** One vertical fader. Pointer or keyboard. Not a native range input so it can be tall and large. */
function fader({ label, max = 255, readout, onInput, locked = false }) {
  const fill = h("div", { class: "f-fill" });
  const track = h("div", { class: "f-track" }, fill);
  const val = h("output", { class: "f-val" }, "0");
  const el = h("div", { class: "fader", role: "slider", tabindex: locked ? "-1" : "0", "aria-label": label, "aria-valuemin": "0", "aria-valuemax": String(max), "aria-valuenow": "0", "aria-orientation": "vertical", "aria-disabled": String(locked) }, track);
  const api = { el, val, dragging: false, locked, value: 0, max };
  const paint = (v, overridden) => {
    api.value = v;
    fill.style.height = `${(v / max) * 100}%`;
    val.textContent = readout(v);
    el.setAttribute("aria-valuenow", String(Math.round(v)));
    el.setAttribute("aria-valuetext", readout(v));
    el.classList.toggle("on", !!overridden);
  };
  const fromPointer = (ev) => {
    const r = track.getBoundingClientRect();
    const f = 1 - (ev.clientY - r.top) / r.height;
    const v = Math.round(Math.max(0, Math.min(1, f)) * max);
    paint(v, true);
    onInput(v);
  };
  el.addEventListener("pointerdown", (e) => { if (api.locked) return; api.dragging = true; el.setPointerCapture(e.pointerId); fromPointer(e); e.preventDefault(); });
  el.addEventListener("pointermove", (e) => { if (api.dragging) fromPointer(e); });
  const end = () => { setTimeout(() => { api.dragging = false; }, 200); };
  el.addEventListener("pointerup", end);
  el.addEventListener("pointercancel", end);
  el.addEventListener("keydown", (e) => {
    if (api.locked) return;
    const big = max > 100 ? 16 : 10, small = e.shiftKey ? big : 1;
    const map = { ArrowUp: small, ArrowRight: small, ArrowDown: -small, ArrowLeft: -small, PageUp: big, PageDown: -big };
    let v = null;
    if (e.key in map) v = api.value + map[e.key];
    else if (e.key === "Home") v = 0;
    else if (e.key === "End") v = max;
    if (v == null) return;
    e.preventDefault();
    v = Math.max(0, Math.min(max, Math.round(v)));
    paint(v, true);
    onInput(v);
  });
  api.set = (v, overridden) => { if (!api.dragging) paint(v, overridden); };
  api.lock = (l) => { api.locked = l; el.setAttribute("aria-disabled", String(l)); el.tabIndex = l ? -1 : 0; el.classList.toggle("locked", l); };
  api.lock(locked);
  paint(0, false);
  return api;
}

export function mount(root) {
  let unlocked = false;
  const strips = new Map();     // channel -> { f, rel, locked }
  const consoleEl = h("div", { class: "console", role: "group", "aria-label": "Faders" });
  const releaseAll = h("button", { class: "btn", type: "button", disabled: true, onclick: () => cmd("fader.release_all", {}).catch(failure) }, "Release all");
  const unlockSw = switchEl({ label: "Unlock Strobe and Prog faders", checked: false, onToggle: (v) => setUnlocked(v) });
  const unlockNote = h("p", { class: "hint" }, "");
  const count = h("span", { class: "small" }, "");

  // Grand master
  const gmVal = h("span");
  const gm = fader({ label: "Grand master", max: 100, readout: (v) => `${Math.round(v)}%`, onInput: (v) => cmdThrottled("master", "master", { value: v / 100 }) });
  gm.el.classList.add("gm");
  const gmBox = h("div", { class: "strip gm-strip" }, h("div", { class: "strip-head" }, h("b", null, "Grand master"), h("span", { class: "small" }, "All dimmers")),
    h("div", { class: "faders" }, h("div", { class: "fcol" }, gm.val, gm.el, h("span", { class: "f-label" }, "Master"), h("span", { class: "f-rel-space" }))));
  void gmVal;

  function setUnlocked(v) {
    unlocked = v;
    unlockSw.set(v);
    for (const s of strips.values()) if (s.locked) {
      s.f.lock(!v);
      if (!v) cmd("fader.release", { ch: s.ch }).catch(() => {});
    }
    unlockNote.textContent = v
      ? "Unlocked. Strobe and Prog faders can turn a light off completely or start its built-in show. Move them gently, and lock them again when you are done."
      : "Locked. At high values the Strobe and Prog channels black the light out or start its own program, so they are held at 0.";
  }

  function build(state) {
    strips.clear();
    const cols = [];
    for (const u of state.units) {
      const g = state.groups.find((x) => x.id === u.group);
      const fs = u.channels.map((c) => {
        const f = fader({ label: `${u.name} ${c.label}${c.locked ? " (locked)" : ""}`, readout: (v) => String(Math.round(v)), locked: c.locked && !unlocked,
          onInput: (v) => cmdThrottled(`fd-${c.ch}`, "fader.set", { ch: c.ch, value: v, unlock: c.locked }) });
        const rel = h("button", { class: "f-rel", type: "button", "aria-label": `Release ${u.name} ${c.label}`, onclick: () => cmd("fader.release", { ch: c.ch }).catch(failure) }, "Release");
        strips.set(c.ch, { f, rel, locked: c.locked, ch: c.ch });
        f.el.classList.toggle("kind-locked", c.locked);
        return h("div", { class: "fcol" }, f.val, f.el, h("span", { class: "f-label" }, c.label, c.locked ? h("i", { class: "lock", "aria-hidden": "true" }, "") : null), rel);
      });
      cols.push(h("div", { class: "strip", "data-unit": u.id },
        h("div", { class: "strip-head" }, h("b", null, u.name), h("span", { class: "small" }, `${g ? g.name + ", " : ""}ch ${u.channels[0].ch}–${u.channels[u.channels.length - 1].ch}`),
          h("button", { class: "btn quiet flash", type: "button", onclick: () => cmd("setup.flash", { id: u.id }).then(() => toast(`Flashing ${u.name}`)).catch(failure) }, "Flash")),
        h("div", { class: "faders" }, fs)));
    }
    consoleEl.replaceChildren(gmBox, ...cols);
    empty.hidden = state.units.length > 0;
  }

  const empty = h("div", { class: "card empty", hidden: true }, h("h3", null, "No lights are set up"), h("p", null, "Add lights in Setup and their channels will show up here."));

  root.append(
    h("div", { class: "page-head" },
      h("div", null, h("h1", null, "Faders"), h("p", { class: "sub" }, "One fader for every channel Lumen controls. A fader you move takes over that channel from everything else until you release it. Blackout still wins.")),
      h("div", { class: "row wrap" }, count, releaseAll)),
    h("section", { class: "card lockbar" },
      h("label", { class: "row spread" }, h("div", { class: "grow" }, h("h3", null, "Strobe and Prog faders"), unlockNote), unlockSw)),
    consoleEl, empty);
  setUnlocked(false);

  const decode = () => {
    if (!store.dmx) return null;
    return atob(store.dmx);
  };
  function paint() {
    const live = store.live;
    if (!live) return;
    const bytes = decode();
    const over = live.faders || {};
    let n = 0;
    for (const [ch, s] of strips) {
      const o = over[String(ch)];
      const v = o != null ? o : bytes ? bytes.charCodeAt(ch - 1) : 0;
      s.f.set(v, o != null);
      s.rel.style.visibility = o != null ? "visible" : "hidden";
      if (o != null) n++;
    }
    gm.set(Math.round(live.master * 100), false);
    releaseAll.disabled = n === 0;
    count.textContent = n ? `${n} fader${n === 1 ? "" : "s"} held by hand` : "All faders follow the lights";
  }

  cmd("dmx.subscribe", { on: true }).catch(() => {});
  const unsub = on("dmx", paint);

  return {
    onState(state) { build(state); paint(); },
    onLive() { paint(); },
    destroy() { cmd("dmx.subscribe", { on: false }).catch(() => {}); unsub(); },
  };
}
