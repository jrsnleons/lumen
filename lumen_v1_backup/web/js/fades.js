// The Transition control in the top bar, and the settings for the other fades.
import { store, cmd, cmdThrottled } from "./api.js";
import { h, slider, segmented, failure } from "./ui.js";
import { kbd } from "./shortcuts.js";

export const fmtT = (s) => (s <= 0 ? "Snap" : `${Number(s.toFixed(1))} s`);

/** Always-visible global transition: chips for the usual times, a slider, and an exact number. */
export function mountTransitionBar(box) {
  const chips = (store.state ? store.state.transition_chips : [0, 0.5, 1, 2, 5]).map((v) =>
    h("button", { class: "chip", type: "button", "data-v": v, "aria-pressed": "false", onclick: () => cmd("fade.set", { transition: v }).catch(failure) }, v === 0 ? "Snap" : String(v)));
  const max = store.state ? store.state.max_transition : 20;
  const sl = slider({ label: "Transition time in seconds", min: 0, max, step: 0.1, value: 2, onInput: (v) => { num.value = v; cmdThrottled("transition", "fade.set", { transition: v }); } });
  const num = h("input", { class: "input num", type: "number", min: 0, max, step: 0.5, value: 2, "aria-label": "Transition seconds",
    onchange: () => cmd("fade.set", { transition: Math.max(0, Math.min(max, Number(num.value) || 0)) }).catch(failure) });
  box.replaceChildren(
    h("span", { class: "trans-label" }, "Transition", kbd("trans_down"), kbd("trans_up")),
    h("div", { class: "chips" }, chips),
    h("div", { class: "trans-slider" }, sl.el),
    h("label", { class: "trans-num" }, num, h("span", { class: "small" }, "s")));
  return {
    update(live) {
      const t = live.fades.transition;
      sl.set(t);
      if (document.activeElement !== num) num.value = Number(t.toFixed(1));
      for (const c of chips) c.setAttribute("aria-pressed", String(Math.abs(Number(c.dataset.v) - t) < 0.001));
    },
  };
}

/** Curve, manual fade and blackout fades. Used on Home (Advanced) and in Setup. */
export function fadeSettings() {
  const numRow = (label, hint, key, max = 60) => {
    const input = h("input", { class: "input num", type: "number", min: 0, max, step: 0.5, "aria-label": label,
      onchange: () => cmd("fade.set", { [key]: Math.max(0, Math.min(max, Number(input.value) || 0)) }).catch(failure) });
    return { input, key, el: h("label", { class: "field" }, h("span", null, label), h("span", { class: "row" }, input, h("span", { class: "small" }, "seconds")), h("span", { class: "hint" }, hint)) };
  };
  const curve = segmented({ label: "Fade curve", value: "linear",
    options: Object.entries(store.state.fade_curves).map(([value, l]) => ({ value, label: value === "smooth" ? "Smooth" : value === "snap" ? "Snap at end" : "Linear" })),
    onSelect: (v) => cmd("fade.set", { curve: v }).catch(failure) });
  const manual = numRow("Manual fade", "How long colour and brightness changes made by hand take. 0 is instant.", "manual_fade", 20);
  const bout = numRow("Blackout fade out", "Time to go dark. 0 is instant.", "blackout_out");
  const bin = numRow("Blackout restore", "Time to come back from blackout.", "blackout_in");
  const el = h("div", { class: "stack" },
    h("div", { class: "field" }, h("span", null, "Fade curve"), curve, h("span", { class: "hint" }, "Shape of every fade: look changes, hand edits, effects in and out, blackout. Smooth eases in and out; Snap at end waits, then jumps.")),
    h("div", { class: "map-grid" }, manual.el, bout.el, bin.el));
  return {
    el,
    update(live) {
      const f = live.fades;
      curve.set(f.curve);
      for (const r of [manual, bout, bin]) if (document.activeElement !== r.input) r.input.value = Number(f[r.key].toFixed(1));
    },
  };
}
