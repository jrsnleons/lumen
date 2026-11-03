// Quick: the beginner screen. Blackout, master, one card per group, colour swatches, the Looks tiles and the Moving looks.
// Every change here goes through the Programmer, so it mixes with whatever is playing.
import iro from "../../vendor/iro.js";
import { cmd, cmdThrottled } from "../api.js";
import { h, slider, toggle, failure, segmented, icon } from "../ui.js";
import { movingSection } from "../moving.js";
import { S, L, group, colourCss, colourOf, look, hexToRgb, rgbToHex } from "../data.js";

const IDS = ["centre", "sides", "floor"];

export function mount(root) {
  const cards = IDS.map((id) => card(id));
  const tiles = looksSection();
  const moving = movingSection();
  const bo = h("button", { type: "button", class: "btn danger big-btn", "aria-pressed": "false", onclick: () => cmd("blackout").catch(failure) }, "Blackout");
  const gm = slider({ label: "Master brightness", min: 0, max: 100, value: 100, fmt: (v) => v + "%", onInput: (v) => cmdThrottled("gm", "master", { value: v / 100 }) });
  const releaseAll = h("button", { type: "button", class: "btn", onclick: () => cmd("quick.release", {}).catch(failure) }, "Release my changes");
  root.append(h("div", { class: "quick" },
    h("div", { class: "row spread wrap" }, h("h1", null, "Quick"), h("div", { class: "row wrap" }, h("label", { class: "row" }, h("span", { class: "small" }, "Master"), h("div", { style: { width: "200px" } }, gm.el)), releaseAll, bo)),
    h("p", { class: "muted" }, "Turn lights on, pick a colour, or bring up a look. Your changes sit on top of the show until you release them."),
    h("div", { class: "qgrid" }, cards.map((c) => c.el)),
    tiles.el, moving.el));
  return {
    update(live) {
      gm.set(Math.round(live.master * 100));
      bo.classList.toggle("fill", live.blackout);
      bo.setAttribute("aria-pressed", live.blackout);
      bo.textContent = live.blackout ? "Blackout on" : "Blackout";
      cards.forEach((c) => c.update(live));
      tiles.update(live);
      moving.update(live);
    },
  };
}

function card(id) {
  const g = group(id);
  let hex = null;
  const sw = new Map();
  const on = toggle({ label: `${g.name} on`, checked: false, onChange: (v) => cmd("quick.group", { id, on: v }).catch(failure) });
  const lvl = slider({ label: `${g.name} brightness`, min: 0, max: 100, value: 0, fmt: (v) => v + "%", onInput: (v) => cmdThrottled("q" + id, "quick.group", { id, level: v / 100 }) });
  const swatches = h("div", { class: "sws", role: "group", "aria-label": `${g.name} colour` }, S().palettes.colour.map((p) => {
    const b = h("button", { type: "button", class: "sw-btn", "aria-pressed": "false", title: p.name, "aria-label": p.name, style: { background: colourCss(p.hex, p.white) },
      onclick: () => cmd("quick.group", { id, hex: p.hex, white: p.white, palette: p.id }).catch(failure) });
    sw.set(p.hex, b);
    return b;
  }));
  let picker = null;
  const wheelBox = h("div", { class: "wheel-box" });
  const more = h("details", null, h("summary", { class: "btn quiet", style: { display: "inline-flex" } }, "More colours"), wheelBox);
  more.addEventListener("toggle", () => {
    if (more.open && !picker) {
      picker = new iro.ColorPicker(wheelBox, { width: 200, color: hex || "#ff9a4d", layout: [{ component: iro.ui.Wheel }, { component: iro.ui.Slider, options: { sliderType: "value" } }] });
      picker.on("input:change", (c) => cmdThrottled("w" + id, "quick.group", { id, hex: c.hexString.toLowerCase(), white: 0 }));
    }
  });
  const rel = h("button", { type: "button", class: "btn quiet", onclick: () => cmd("quick.release", { id }).catch(failure) }, "Release");
  const el = h("section", { class: "card qcard", "aria-label": g.name },
    h("header", null, h("h2", null, g.name), h("label", { class: "row" }, h("span", { class: "small" }, "On"), on)),
    lvl.el, swatches, more, h("div", { class: "row spread" }, h("span", { class: "small", "data-state": "1" }), rel));
  const state = el.querySelector("[data-state]");
  return {
    el,
    update(live) {
      const par = g.pars[0];
      const [c, level] = live.lens[par];
      const gain = Math.max(live.master * (1 - live.bo), 0.01);
      const l = Math.min(1, level / gain);
      on.checked = level > 0.02;
      lvl.set(Math.round(l * 100));
      hex = c;
      const mine = live.src[par] && live.src[par].colour === "programmer";
      state.textContent = mine ? "Changed by you" : "Following the show";
      rel.disabled = !g.pars.some((p) => live.src[p] && (live.src[p].colour === "programmer" || live.src[p].intensity === "programmer"));
    },
  };
}

function looksSection() {
  const fade = slider({ label: "Fade time for looks", min: 0, max: 10, step: 0.5, value: S().settings.transition, fmt: (v) => (v === 0 ? "Instant" : v + " s") });
  const looks = S().palettes.looks.filter((l) => S().pages.some((p) => p.slots.some((b) => b && b.id === "look-" + l.id)));
  const tiles = new Map();
  const grid = h("div", { class: "looks-grid" }, looks.map((l) => {
    const bars = IDS.map((gid) => {
      const b = l.blocks.find((x) => x.pars.some((p) => group(gid).pars.includes(p)));
      const c = b && colourOf(b.colour);
      return h("i", { style: { background: c ? colourCss(c.hex, c.white) : "var(--s3)" } });
    });
    const t = h("button", { type: "button", class: "look-tile", "aria-pressed": "false", onclick: () => cmd("quick.look", { id: l.id, fade: fade.input.value === "" ? null : Number(fade.input.value) }).catch(failure) }, h("span", { class: "bars", "aria-hidden": "true" }, bars), l.name);
    tiles.set("look-" + l.id, t);
    return t;
  }));
  const el = h("section", { class: "stack", "aria-label": "Looks" }, h("div", { class: "row spread wrap" }, h("h2", { style: { fontSize: "17px" } }, "Looks"), h("label", { class: "row" }, h("span", { class: "small" }, "Fade"), h("div", { style: { width: "220px" } }, fade.el))), grid);
  return {
    el,
    update(live) {
      for (const [pid, t] of tiles) {
        const st = live.pbs[pid];
        const on = !!(st && !st.releasing && st.w > 0.5);
        t.classList.toggle("active", on);
        t.setAttribute("aria-pressed", on);
      }
    },
  };
}
