import { store, cmd, cmdThrottled } from "../api.js";
import { h, slider, switchEl, segmented, failure, fmtPct } from "../ui.js";
import { wheel, glow, hexToRgb, rgbToHex } from "../color.js";
import { createStage } from "../stage.js";
import { followCard } from "../follow.js";
import { fadeSettings } from "../fades.js";
import { kbd } from "../shortcuts.js";

const ADV_KEY = "lumen.advanced";
const UNIT_KEY = "lumen.units";
const read = (k, d) => { try { const v = localStorage.getItem(k); return v == null ? d : v; } catch { return d; } };
const write = (k, v) => { try { localStorage.setItem(k, v); } catch { /* private window */ } };

function textOn(hex) {
  const [r, g, b] = hexToRgb(hex);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.5 ? "#000" : "#fff";
}

/** Exact numbers for one group: 0-255 or percent, hex, fade override, hold. Hidden unless Advanced is on. */
function advancedBlock(cfg, units) {
  const id = cfg.id;
  const rows = [["level", "Brightness"], ["r", "Red"], ["g", "Green"], ["b", "Blue"]];
  if (cfg.has_white) rows.push(["w", "White"]);
  const fields = {};
  let unit = units.get();   // "255" or "pct"
  const toDisplay = (v) => (unit === "pct" ? Math.round(v * 100) : Math.round(v * 255));
  const fromDisplay = (d) => Math.max(0, Math.min(1, d / (unit === "pct" ? 100 : 255)));
  const current = () => lastGroup || { level: 0, color: "#000000", white: 0 };
  let lastGroup = null;

  function send(key, v01) {
    const g = current();
    if (key === "level") return cmdThrottled(`lvl-${id}`, "group", { id, level: v01 });
    if (key === "w") return cmdThrottled(`wh-${id}`, "group", { id, white: v01 });
    const [r, gr, b] = hexToRgb(g.color);
    const rgb = { r, g: gr, b }; rgb[key] = v01;
    cmdThrottled(`col-${id}`, "group", { id, color: rgbToHex(rgb.r, rgb.g, rgb.b) });
  }

  const rowEls = rows.map(([key, label]) => {
    const max = () => (unit === "pct" ? 100 : 255);
    const sl = slider({ label: `${cfg.name} ${label}`, min: 0, max: 255, step: 1, value: 0, onInput: (v) => { num.value = unit === "pct" ? Math.round(v / 2.55) : v; send(key, v / 255); } });
    const num = h("input", { class: "input num", type: "number", min: 0, step: 1, "aria-label": `${cfg.name} ${label} value`, inputmode: "numeric",
      onchange: () => { const v = fromDisplay(Number(num.value) || 0); sl.set(Math.round(v * 255)); num.value = toDisplay(v); send(key, v); } });
    fields[key] = { sl, num, max };
    return h("div", { class: "exact-row" }, h("span", null, label), sl.el, num);
  });

  const hex = h("input", { class: "input", type: "text", maxlength: 7, spellcheck: "false", autocomplete: "off", "aria-label": `${cfg.name} colour as hex`,
    onchange: () => {
      const v = hex.value.trim();
      if (!/^#?[0-9a-fA-F]{6}$/.test(v)) { hex.value = current().color; return; }
      cmd("group", { id, color: (v.startsWith("#") ? v : "#" + v).toLowerCase() }).catch(failure);
    } });
  const unitSeg = segmented({ label: "Number format", value: unit, options: [{ value: "255", label: "0–255" }, { value: "pct", label: "%" }],
    onSelect: (v) => { unit = v; units.set(v); unitSeg.set(v); paint(); } });
  const fade = h("input", { class: "input num", type: "number", min: 0, max: 60, step: 0.5, placeholder: "Global", "aria-label": `${cfg.name} fade time override in seconds`,
    onchange: () => cmd("group.config", { id, fade: fade.value === "" ? null : Number(fade.value) }).catch(failure) });
  const holdSw = switchEl({ label: `${cfg.name} hold`, checked: false, onToggle: (v) => cmd("group.config", { id, hold: v }).catch(failure) });

  const el = h("div", { class: "adv" },
    h("div", { class: "row spread wrap" }, h("h4", null, "Exact values"), unitSeg),
    h("div", { class: "exact" }, rowEls),
    h("label", { class: "field" }, h("span", { class: "small" }, "Hex colour"), hex),
    h("div", { class: "adv-two" },
      h("label", { class: "field" }, h("span", { class: "small" }, "Fade for this group (seconds)"), h("span", { class: "row" }, fade,
        h("button", { class: "btn quiet", type: "button", onclick: () => { fade.value = ""; cmd("group.config", { id, fade: null }).catch(failure); } }, "Use global"))),
      h("div", { class: "field" }, h("span", { class: "small" }, "Hold"), h("label", { class: "row" }, holdSw, h("span", { class: "small" }, "Ignore look changes")))));

  function paint() {
    if (!lastGroup) return;
    const g = lastGroup, [r, gr, b] = hexToRgb(g.color);
    const vals = { level: g.level, r, g: gr, b, w: g.white };
    for (const [key, f] of Object.entries(fields)) {
      f.sl.set(Math.round(vals[key] * 255));
      if (document.activeElement !== f.num) f.num.value = toDisplay(vals[key]);
      f.num.max = unit === "pct" ? 100 : 255;
    }
    if (document.activeElement !== hex) hex.value = g.color;
    if (document.activeElement !== fade) fade.value = g.fade == null ? "" : g.fade;
    holdSw.set(g.hold);
  }
  return { el, update(g) { lastGroup = g; paint(); } };
}

function groupCard(cfg, swatches, units) {
  const id = cfg.id;
  const sw = switchEl({ label: `${cfg.name} on or off`, checked: false, onToggle: (on) => cmd("group", { id, on }).catch(failure) });
  const lvl = slider({ label: `${cfg.name} brightness`, onInput: (v) => cmdThrottled(`lvl-${id}`, "group", { id, level: v / 100 }), value: 0 });
  const lvlVal = h("span", { class: "val" }, "0%");
  const chip = h("div", { class: "live-chip" }, "Off");
  const fxNote = h("p", { class: "hint", hidden: true });
  const holdTag = h("span", { class: "tag", hidden: true }, "Hold");
  const edited = h("div", { class: "edited", hidden: true }, h("span", null, "Changed by hand"),
    h("button", { class: "btn quiet", type: "button", onclick: () => cmd("release", { id }).catch(failure) }, "Back to look"));

  const swEls = swatches.map((s) => {
    const b = h("button", { class: "swatch", type: "button", "aria-pressed": "false", "aria-label": s.name, title: s.name,
      onclick: () => cmd("group", { id, color: s.color, white: s.white }).catch(failure) }, h("i", { style: { background: s.color } }));
    b.sw = s;
    return b;
  });

  const wh = wheel({ label: `${cfg.name} custom colour`, onInput: (hex) => cmdThrottled(`col-${id}`, "group", { id, color: hex, white: 0 }) });
  let whiteSl = null, whiteVal = null, whiteField = null;
  if (cfg.has_white) {
    whiteSl = slider({ label: `${cfg.name} extra white`, onInput: (v) => cmdThrottled(`wh-${id}`, "group", { id, white: v / 100 }) });
    whiteVal = h("span", { class: "val" }, "0%");
    whiteField = h("div", { class: "field", style: { width: "100%" } }, h("div", { class: "field-head" }, h("span", null, "Extra white"), whiteVal), whiteSl.el);
  }
  const adv = advancedBlock(cfg, units);

  const el = h("section", { class: "card gcard", "aria-label": cfg.name },
    h("header", null, h("div", { class: "grow" }, h("h3", null, cfg.name, holdTag), h("p", { class: "small" }, cfg.hint)), sw),
    chip, fxNote, edited,
    h("div", { class: "field" }, h("div", { class: "field-head" }, h("span", null, "Brightness"), lvlVal), lvl.el),
    h("div", { class: "field" }, h("span", { class: "field-head" }, "Colour"), h("div", { class: "swatches" }, swEls)),
    h("details", { class: "more" }, h("summary", null, "More colours"), h("div", { class: "wheel-wrap" }, wh.el, whiteField)),
    adv.el);

  const fxName = () => store.live && store.live.effect.active && store.state.effect_types[store.live.effect.active].label;
  function update(g) {
    const on = g.level > 0.01;
    sw.set(on);
    lvl.set(Math.round(g.level * 100));
    lvlVal.textContent = fmtPct(g.level);
    const col = glow(g.shown, g.lit);
    chip.style.background = col || "";
    chip.style.color = col ? textOn(col) : "";
    chip.textContent = !on ? "Off" : g.lit < 0.01 ? "Dark (master or blackout)" : `On at ${fmtPct(g.lit)}`;
    edited.hidden = !g.man;
    holdTag.hidden = !g.hold;
    fxNote.hidden = !(g.fx && !g.man);
    if (g.fx) fxNote.textContent = `Colour and brightness are moving with the ${String(fxName() || "effect").toLowerCase()} effect.`;
    wh.set(g.color);
    if (whiteSl) { whiteSl.set(Math.round(g.white * 100)); whiteVal.textContent = fmtPct(g.white); }
    for (const b of swEls) {
      const s = b.sw;
      b.setAttribute("aria-pressed", String(s.color.toLowerCase() === g.color.toLowerCase() && Math.abs(s.white - g.white) < 0.06));
    }
    adv.update(g);
  }
  return { el, update };
}

export function mount(root) {
  const stage = createStage();
  const fol = followCard();
  const fades = fadeSettings();
  const units = { get: () => read(UNIT_KEY, "255"), set: (v) => write(UNIT_KEY, v) };

  const master = slider({ label: "Master brightness", value: 100, onInput: (v) => cmdThrottled("master", "master", { value: v / 100 }) });
  const masterVal = h("span", { class: "val" }, "100%");
  const bo = h("button", { class: "blackout-big", type: "button", "aria-pressed": "false", onclick: () => cmd("blackout", {}).catch(failure) },
    h("b", null, "Blackout"), h("span", null, "Turn every light off"), kbd("blackout"));

  const lookName = h("b", null, "");
  const fxLabel = h("span", null, "");
  const fxChip = h("span", { class: "fx-chip", hidden: true }, fxLabel,
    h("button", { class: "btn", type: "button", onclick: () => cmd("effect.stop", {}).catch(failure) }, "Stop effect", kbd("stop_effect")));
  const backAll = h("button", { class: "btn quiet", type: "button", hidden: true, onclick: () => cmd("release", {}).catch(failure) }, "Back to look", kbd("release"));
  const now = h("div", { class: "now" }, h("span", null, "On stage now: ", lookName), h("span", { class: "row wrap" }, fxChip, backAll));

  const advOn = read(ADV_KEY, "0") === "1";
  const advSw = switchEl({ label: "Advanced controls", checked: advOn, onToggle: (v) => { advSw.set(v); write(ADV_KEY, v ? "1" : "0"); root.classList.toggle("is-advanced", v); } });
  root.classList.toggle("is-advanced", advOn);

  const groupsEl = h("div", { class: "groups" });
  const fadeCard = h("section", { class: "card adv-only", "aria-label": "Fade settings" }, h("h3", { style: { marginBottom: "12px" } }, "Fades"), fades.el);

  root.append(
    h("div", { class: "page-head" },
      h("div", null, h("h1", null, "Home"), h("p", { class: "sub" }, "Change the lights right now. Everything here happens live.")),
      h("label", { class: "row adv-toggle" }, h("span", null, "Advanced"), advSw)),
    h("div", { class: "stack" },
      h("div", { class: "home-top" },
        h("section", { class: "card master", "aria-label": "Master brightness" }, h("div", { class: "field-head" }, h("h3", null, "Master brightness", kbd("master_down"), kbd("master_up")), masterVal), master.el,
          h("p", { class: "hint" }, "Dims every group together.")),
        bo),
      h("div", { class: "home-mid" }, h("section", { class: "card" }, stage.el, now), fol.el),
      groupsEl,
      fadeCard));

  const cards = new Map();
  let builtKey = "";

  return {
    onState(state) {
      stage.build(state.units);
      const key = JSON.stringify([state.groups.map((g) => [g.id, g.name, g.has_white]), state.swatches]);
      if (key === builtKey) return;
      builtKey = key;
      cards.clear();
      groupsEl.replaceChildren();
      for (const g of state.groups) {
        const c = groupCard(g, state.swatches, units);
        cards.set(g.id, c);
        groupsEl.append(c.el);
      }
      if (store.live) this.onLive(store.live);
    },
    onLive(live) {
      stage.update(live);
      fol.update(live);
      fades.update(live);
      master.set(Math.round(live.master * 100));
      masterVal.textContent = fmtPct(live.master);
      bo.setAttribute("aria-pressed", String(live.blackout));
      bo.firstChild.textContent = live.blackout ? "Lights are off" : "Blackout";
      bo.children[1].textContent = live.blackout ? "Press again to bring them back" : "Turn every light off";
      const look = store.state.looks.find((l) => l.id === live.look_id);
      const edited = live.groups.some((g) => g.man);
      lookName.textContent = live.follow.state === "live" && live.follow.enabled ? "Follow screen" : (look ? look.name : "Custom colours") + (edited ? " (changed by hand)" : "");
      backAll.hidden = !edited || !look;
      const fx = live.effect.active;
      fxChip.hidden = !fx;
      if (fx) fxLabel.textContent = `Effect: ${store.state.effect_types[fx].label}`;
      for (const g of live.groups) { const c = cards.get(g.id); if (c) c.update(g); }
    },
    destroy() { fol.destroy(); },
  };
}
