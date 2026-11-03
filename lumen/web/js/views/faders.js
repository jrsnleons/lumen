// Faders: the eight executors with their modifiers, and a page of raw DMX channels (strobe and program stay locked).
import { cmd, cmdThrottled, dmxSubscribe } from "../api.js";
import { h, segmented, icon, keycap, prettyKey, failure, toast } from "../ui.js";
import { S, L, keysFor, findButton, ownedOf } from "../data.js";
import { lensStrip } from "../lens.js";
import { withStrobe } from "../sheets.js";

let tab = "exec", unitId = null;

export function mount(root, ctx) {
  const body = h("div");
  const tabs = segmented({ label: "Faders", value: tab, options: [{ value: "exec", label: "Executors" }, { value: "dmx", label: "DMX channels" }], onSelect: (v) => { tab = v; draw(); } });
  root.append(h("div", { class: "pagebar", style: { padding: "12px" } }, tabs), body);
  let upd = () => {}, dmxCb = null;

  function vfader(label, min, max, value, onInput, step = 1) {
    const i = h("input", { type: "range", class: "vfader", min, max, step, value, "aria-label": label, orient: "vertical" });
    i.addEventListener("input", () => onInput(Number(i.value)));
    return i;
  }

  function drawExec() {
    const strips = [];
    const wrap = h("div", { class: "fader-wrap" });
    S().executors.forEach((ex, i) => {
      const def = ex.pb ? (ex.pb.startsWith("cl:") ? { name: S().cuelists.find((c) => c.id === ex.pb.slice(3)).name, items: [], effects: [], priority: "base" } : (findButton(ex.pb) || {}).b) : null;
      const val = h("span", { class: "mono small" }, "100%");
      const f = vfader(`Executor ${i + 1} level`, 0, 100, 100, (v) => { val.textContent = v + "%"; ex.pb && cmdThrottled("fx" + i, "exec.level", { slot: i, value: v / 100 }); });
      f.disabled = !ex.pb;
      const press = (name, args = {}) => cmd(name, { slot: i, ...args }).catch((e) => { if (/strobe/i.test(e.message)) return withStrobe(name, { slot: i, ...args }, true).catch(failure); failure(e); });
      const flash = h("button", { type: "button", class: "btn", disabled: !ex.pb, onpointerdown: (e) => { flash.setPointerCapture(e.pointerId); press("exec.flash", { on: true }); }, onpointerup: () => cmd("exec.flash", { slot: i, on: false }).catch(() => {}), onpointercancel: () => cmd("exec.flash", { slot: i, on: false }).catch(() => {}) }, "Flash");
      const strip = h("div", { class: "fstrip" },
        h("strong", { style: { fontSize: "12px", textAlign: "center" } }, def ? def.name : "Empty"), def ? lensStrip(ownedOf(def)) : h("span", { class: "small" }, "Nothing assigned"),
        f, val,
        h("div", { class: "btn-row", style: { justifyContent: "center" } },
          h("button", { type: "button", class: "btn", disabled: !ex.pb, onclick: () => (ex.pb && ex.pb.startsWith("cl:") ? press("exec.go") : press("exec.press")) }, ex.pb && ex.pb.startsWith("cl:") ? "Go" : "On/off"),
          h("button", { type: "button", class: "btn", disabled: !ex.pb || !ex.pb.startsWith("cl:"), onclick: () => cmd("cue.pause").catch(failure) }, "Pause"), flash),
        h("span", { class: "small" }, def ? (def.priority || "normal")[0].toUpperCase() + (def.priority || "normal").slice(1) : ""), keycap(prettyKey(keysFor("exec" + (i + 1))[0])));
      wrap.append(strip);
      strips.push({ f, val, ex });
    });
    const mod = (label, min, max, value, fmt, send, extra) => {
      const val = h("span", { class: "mono small" }, fmt(value));
      const f = vfader(label, min, max, value, (v) => { val.textContent = fmt(v); send(v); });
      wrap.append(h("div", { class: "fstrip narrow" }, h("strong", { style: { fontSize: "12px" } }, label), f, val, extra || null));
      return { f, val, fmt };
    };
    const sa = mod("Speed A", 25, 400, 100, (v) => (v / 100).toFixed(2) + "x", (v) => cmdThrottled("sa", "speed", { a: v / 100 }));
    const sb = mod("Speed B", 25, 400, 100, (v) => (v / 100).toFixed(2) + "x", (v) => cmdThrottled("sb", "speed", { b: v / 100 }));
    const fr = mod("Fade rate", 25, 400, 100, (v) => (v / 100).toFixed(2) + "x", (v) => cmdThrottled("fr", "fade_rate", { value: v / 100 }));
    const pf = mod("Programmer fade", 0, 100, 0, (v) => (v === 0 ? "Instant" : (v / 10).toFixed(1) + " s"), (v) => cmdThrottled("pf", "transition", { programmer_fade: v / 10 }));
    const gm = mod("Grand master", 0, 100, 100, (v) => v + "%", (v) => cmdThrottled("gm", "master", { value: v / 100 }));
    body.replaceChildren(wrap);
    upd = (live) => {
      strips.forEach(({ f, val, ex }) => {
        if (!ex.pb || document.activeElement === f) return;
        const st = ex.pb.startsWith("cl:") ? live.cuelists[ex.pb.slice(3)] : live.pbs[ex.pb];
        const lvl = Math.round((st ? st.level : 1) * 100);
        f.value = lvl; val.textContent = lvl + "%";
      });
      const set = (m, v) => { if (document.activeElement !== m.f) { m.f.value = v; m.val.textContent = m.fmt(v); } };
      set(sa, Math.round(live.speed_a * 100)); set(sb, Math.round(live.speed_b * 100)); set(fr, Math.round(live.fade_rate * 100));
      set(pf, Math.round(live.tr.programmer_fade * 10)); set(gm, Math.round(live.master * 100));
    };
  }

  function drawDmx() {
    const units = S().rig.units;
    if (!units.find((u) => u.id === unitId)) unitId = units[0].id;
    const unit = units.find((u) => u.id === unitId);
    const sel = h("select", { class: "input", "aria-label": "Light", onchange: () => { unitId = sel.value; drawDmx(); } }, units.map((u) => h("option", { value: u.id, selected: u.id === unitId }, `${u.name} (address ${u.address})`)));
    const locked = new Set(S().rig.locked);
    const grid = h("div", { class: "chgrid" });
    const cells = [];
    const LAB = { intensity: "Dim", red: "R", green: "G", blue: "B", white: "W", strobe: "Strobe", mode: "Prog", other: "Spare" };
    for (const c of S().rig.profiles[unit.profile]) {
      const ch = unit.address + c.offset, lk = locked.has(ch);
      const vv = h("span", { class: "vv" }, "0");
      const held = h("span", { class: "small" }, "");
      const f = vfader(`Channel ${ch} ${LAB[c.attr]}`, 0, 255, 0, (v) => { vv.textContent = v; cmdThrottled("ch" + ch, "fader.set", { ch, value: v }); });
      f.disabled = lk;
      const rel = h("button", { type: "button", class: "btn quiet", style: { height: "22px", padding: "0 4px" }, onclick: () => cmd("fader.release", { ch }).catch(failure) }, "Release");
      rel.hidden = true;
      grid.append(h("div", { class: "ch" + (lk ? " locked" : "") }, h("span", { class: "no" }, ch), f, vv, h("span", null, LAB[c.attr]), lk ? h("span", { class: "small", title: "Strobe and program channels stay off. Lumen makes strobe by flashing the dimmer." }, icon("lock", 12), " Locked") : held, rel));
      cells.push({ ch, f, vv, held, rel });
    }
    body.replaceChildren(h("div", { class: "pagebar", style: { padding: "0 12px 8px" } }, sel, h("button", { type: "button", class: "btn", onclick: () => cmd("fader.release").catch(failure) }, "Release all faders"),
      h("span", { class: "small" }, "A fader here replaces what the show sends on that channel. Strobe and program channels are locked.")), grid);
    upd = (live) => {
      const frame = S().__dmx;
      cells.forEach((c) => {
        const o = live.overrides[c.ch];
        c.held.textContent = o != null ? "Held" : "";
        c.rel.hidden = o == null;
        if (document.activeElement !== c.f) { const v = o != null ? o : (dmxFrame ? dmxFrame[c.ch - 1] : 0); c.f.value = v; c.vv.textContent = v; }
      });
    };
  }
  let dmxFrame = null;
  function draw() { dmxSubscribe(tab === "dmx"); (tab === "exec" ? drawExec : drawDmx)(); if (L()) upd(L()); }
  draw();
  return { update: (live) => upd(live), dmx: (arr) => { dmxFrame = arr; }, destroy: () => dmxSubscribe(false) };
}
