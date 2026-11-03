// Follow screen: lights take their colours from a picture (a ProPresenter NDI output, for instance).
import { store, cmd, cmdThrottled } from "./api.js";
import { h, slider, switchEl, segmented, failure, toast } from "./ui.js";
import { glow } from "./color.js";

const ZONE_ORDER = ["whole", "left", "centre", "right", "bottom"];
const ZONE_SHORT = { whole: "Whole", left: "Left", centre: "Centre", right: "Right", bottom: "Bottom", top: "Top", edges: "Edges" };

const STATE_TEXT = {
  off: () => "Off",
  waiting: () => "Waiting for the first picture",
  live: () => "Following",
  lost: () => "No picture. Holding the last colours, then going back to the look",
};

/** Plain words for what is happening. */
export function followStatusText(f) {
  if (!f.enabled) return f.runtime_missing ? "NDI is not installed yet. See Setup, Follow screen." : "Off";
  if (f.state === "unavailable" || f.state === "error" || f.state === "searching" || f.state === "connecting") return f.message || STATE_TEXT.waiting();
  const base = (STATE_TEXT[f.state] || STATE_TEXT.off)();
  return f.state === "live" ? `${base} “${f.cfg.source}”${f.fps ? ` at ${Math.round(f.fps)} pictures a second` : ""}` : `${base}${f.message ? `. ${f.message}` : ""}`;
}

/** Small thumbnail of the source plus the colours being sampled from it. */
export function followPreview() {
  const img = h("img", { class: "fol-thumb", alt: "Small preview of the picture Lumen is reading", decoding: "async", hidden: true });
  const blank = h("div", { class: "fol-thumb blank" }, "No picture yet");
  const sw = {};
  const swEls = ZONE_ORDER.map((z) => {
    const chip = h("i");
    const name = h("span", null, ZONE_SHORT[z]);
    sw[z] = chip;
    return h("div", { class: "fol-sw", "data-zone": z }, chip, name);
  });
  const el = h("div", { class: "fol-preview" }, h("div", { class: "fol-frame" }, blank, img), h("div", { class: "fol-swatches", role: "img", "aria-label": "Colours sampled from the screen" }, swEls));
  let timer = null, shown = false;
  const poll = () => {
    clearTimeout(timer);
    if (!el.isConnected && shown) return;
    if (!document.hidden && shown) img.src = `/api/follow/thumb.png?t=${Date.now()}`;
    timer = setTimeout(poll, 330);
  };
  img.onload = () => { img.hidden = false; blank.hidden = true; };
  return {
    el,
    update(f) {
      const picture = f.enabled && f.has_picture;
      if (picture !== shown) {
        shown = picture;
        if (shown) poll(); else { clearTimeout(timer); img.hidden = true; blank.hidden = false; }
      }
      for (const z of ZONE_ORDER) {
        const v = f.zones && f.zones[z];
        const col = f.enabled && v ? glow(v.hex, Math.max(0.25, v.level)) : null;
        sw[z].style.background = col || "";
        sw[z].classList.toggle("empty", !col);
      }
    },
    destroy() { clearTimeout(timer); shown = false; },
  };
}

function runtimeMissing() {
  const rt = store.state.follow_runtime;
  return !rt.available;
}

/** The compact card on Home: switch, one plain status line, preview. */
export function followCard() {
  const status = h("p", { class: "fol-status" }, "");
  const sw = switchEl({ label: "Follow screen", checked: false, onToggle: (on) => cmd("follow.set", { enabled: on }).catch(failure) });
  const prev = followPreview();
  const source = h("p", { class: "small" }, "");
  const el = h("section", { class: "card fol-card", "aria-label": "Follow screen" },
    h("header", { class: "row spread" }, h("div", { class: "grow" }, h("h3", null, "Follow screen"), source), sw),
    status, prev.el,
    h("p", { class: "hint" }, "Lights take their colour from the picture. Source, zones and tuning are in ", h("a", { href: "#/setup" }, "Setup"), "."));
  return {
    el,
    update(live) {
      const f = Object.assign({}, live.follow, { runtime_missing: runtimeMissing() });
      sw.set(f.enabled);
      const src = f.cfg.source;
      source.textContent = src ? `Source: ${src}` : "No source chosen yet";
      status.textContent = followStatusText(f);
      status.dataset.state = f.enabled ? f.state : "off";
      prev.update(f);
    },
    destroy() { prev.destroy(); },
  };
}

/** Everything about Follow screen, for Setup. */
export function followPanel() {
  const set = (patch) => cmd("follow.set", patch).catch(failure);
  const setSoft = (key, v) => cmdThrottled(`fol-${key}`, "follow.set", { [key]: v });

  const runtimeBox = h("div", { class: "fol-runtime" });
  const sw = switchEl({ label: "Follow screen", checked: false, onToggle: (on) => set({ enabled: on }) });
  const status = h("p", { class: "fol-status" }, "");
  const select = h("select", { class: "input", "aria-label": "Source", onchange: () => set({ source: select.value }) });
  const refresh = h("button", { class: "btn", type: "button", onclick: () => { cmd("follow.refresh", {}).then(() => toast("Looking for sources on the network.")).catch(failure); } }, "Refresh list");
  const prev = followPreview();

  const mapping = segmented({ label: "Mapping", value: "whole", options: [
    { value: "whole", label: "Whole screen" }, { value: "zones", label: "Zones" }, { value: "custom", label: "Per group" }], onSelect: (v) => set({ mapping: v }) });
  const mapNote = h("p", { class: "hint" }, "");
  const assignBox = h("div", { class: "assign" });
  const mode = segmented({ label: "Colour", value: "average", options: [{ value: "average", label: "Average" }, { value: "dominant", label: "Dominant" }], onSelect: (v) => set({ colour_mode: v }) });
  const bright = segmented({ label: "Brightness", value: "follow", options: [{ value: "follow", label: "Follow the picture" }, { value: "fixed", label: "Fixed" }], onSelect: (v) => set({ brightness: v }) });
  const hold = switchEl({ label: "Keep the last colour when the picture is black", checked: true, onToggle: (v) => set({ hold_dark: v }) });

  const sliders = {};
  const mk = (key, title, hint, { min, max, step = 1, scale = 100, fmt }) => {
    const val = h("span", { class: "val" }, "");
    const sl = slider({ label: title, min, max, step, value: min, onInput: (v) => { val.textContent = fmt(v / scale); setSoft(key, v / scale); } });
    sliders[key] = { sl, val, scale, fmt, min };
    return h("div", { class: "field" }, h("div", { class: "field-head" }, h("span", null, title), val), sl.el, h("p", { class: "hint" }, hint));
  };
  const pct = (v) => `${Math.round(v * 100)}%`;
  const speedWord = (v) => (v < 0.2 ? "Very smooth" : v < 0.45 ? "Smooth" : v < 0.7 ? "Medium" : v < 0.9 ? "Quick" : "Instant");
  const fSpeed = mk("response", "Response speed", "Slow is calm and avoids flicker. Fast follows every change.", { min: 0, max: 100, fmt: speedWord });
  const fSat = mk("saturation", "Saturation boost", "Makes pale picture colours richer on the lights.", { min: 50, max: 300, fmt: (v) => `${Math.round(v * 100)}%` });
  const fFixed = mk("fixed_level", "Fixed brightness", "Lights stay at this level while the colour follows.", { min: 0, max: 100, fmt: pct });
  const fMin = mk("min_level", "Minimum brightness", "Lights never go dimmer than this while following.", { min: 0, max: 100, fmt: pct });
  const fBlack = mk("ignore_black", "Ignore dark pixels below", "Black borders and shadows do not pull the colour down.", { min: 0, max: 50, fmt: pct });
  const fWhite = mk("ignore_white", "Ignore near-white pixels above", "White lyrics and slides do not wash the colour out. 100% turns this off.", { min: 50, max: 100, fmt: (v) => (v >= 0.999 ? "Off" : pct(v)) });
  const fixedField = fFixed, minField = fMin;

  const el = h("div", { class: "stack" },
    h("div", { class: "row spread" }, h("div", { class: "grow" }, h("h3", null, "Follow the screen"), status), sw),
    runtimeBox,
    h("div", { class: "field" }, h("span", { class: "small" }, "Source"), h("div", { class: "row wrap" }, h("div", { class: "grow" }, select), refresh)),
    prev.el,
    h("div", { class: "field" }, h("span", { class: "field-head" }, "Which part of the screen each light follows"), mapping, mapNote, assignBox),
    h("div", { class: "controls" },
      h("div", { class: "field" }, h("span", { class: "field-head" }, "Colour from each area"), mode, h("p", { class: "hint" }, "Average blends everything. Dominant picks the strongest colour, which suits a photo with one bright subject.")),
      fSpeed, fSat,
      h("div", { class: "field" }, h("span", { class: "field-head" }, "Brightness"), bright), h("div", { class: "field" }),
      fixedField, minField, fBlack, fWhite),
    h("label", { class: "row spread" }, h("span", null, "Keep the last colour when the picture is black"), hold));

  function build(live) {
    const f = live.follow, st = store.state;
    const names = f.sources || [];
    const opts = [h("option", { value: "" }, names.length ? "Choose a source" : "Looking for sources…")];
    for (const n of names) opts.push(h("option", { value: n }, n));
    if (f.cfg.source && !names.includes(f.cfg.source)) opts.push(h("option", { value: f.cfg.source }, `${f.cfg.source} (not seen right now)`));
    select.replaceChildren(...opts);
    select.value = f.cfg.source || "";
    select.dataset.key = names.join("|") + "|" + f.cfg.source;

    const rt = st.follow_runtime;
    runtimeBox.replaceChildren(rt.available
      ? h("p", { class: "hint" }, `NDI receiver ready${rt.version ? ` (${rt.version.split(" ")[0].replace(/^NDI /, "")})` : ""}. Point it at ProPresenter's NDI output when that is running; it will appear in the list above.`)
      : h("div", { class: "warn", role: "note" }, h("b", null, "NDI receiving is not installed. "), "Lumen cannot see NDI sources until this is done:",
          h("ol", { class: "steps-list" }, rt.steps.map((s) => h("li", null, s))),
          rt.error ? h("p", { class: "hint" }, `Details: ${rt.error}`) : null,
          h("p", { class: "hint" }, "The built-in test pattern in the source list works without NDI.")));

    assignBox.replaceChildren(...st.groups.map((g) => {
      const sel = h("select", { class: "input", "aria-label": `${g.name} follows`, onchange: () => set({ assign: { [g.id]: sel.value } }) },
        st.follow_assign.map((z) => h("option", { value: z }, z === "sides" ? "Left or right by position" : z === "none" ? "Leave alone (follows the look)" : st.follow_zones[z])));
      sel.dataset.gid = g.id;
      return h("label", { class: "assign-row" }, h("span", null, g.name), sel);
    }));
  }

  let builtKey = "";
  return {
    el,
    update(live) {
      const f = Object.assign({}, live.follow, { runtime_missing: runtimeMissing() });
      const key = JSON.stringify([f.sources, f.cfg.source, store.state.rev, store.state.follow_runtime.available]);
      if (key !== builtKey && !(document.activeElement === select)) { builtKey = key; build(live); }
      sw.set(f.enabled);
      status.textContent = followStatusText(f);
      status.dataset.state = f.enabled ? f.state : "off";
      prev.update(f);
      const c = f.cfg;
      mapping.set(c.mapping);
      mapNote.textContent = c.mapping === "whole" ? "Every light follows the colour of the whole screen."
        : c.mapping === "zones" ? "Left third to the left side lights, right third to the right side lights, centre third to the centre truss, bottom third to the floor uplights."
        : "Choose a part of the screen for each group.";
      assignBox.hidden = c.mapping !== "custom";
      for (const sel of assignBox.querySelectorAll("select")) if (document.activeElement !== sel) sel.value = c.assign[sel.dataset.gid] || "whole";
      mode.set(c.colour_mode);
      bright.set(c.brightness);
      hold.set(c.hold_dark);
      for (const [key, s] of Object.entries(sliders)) { s.sl.set(Math.round(c[key] * s.scale)); s.val.textContent = s.fmt(c[key]); }
      fixedField.sl.el.closest(".field").hidden = c.brightness !== "fixed";
      minField.sl.el.closest(".field").hidden = c.brightness !== "follow";
    },
    destroy() { prev.destroy(); },
  };
}
