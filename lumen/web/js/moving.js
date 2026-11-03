// Moving looks for the beginner screens: tiles, a Speed control and a Stop button. Quick and Run share it.
import { cmd } from "./api.js";
import { h, segmented, icon, failure, keycap, prettyKey, isMac } from "./ui.js";
import { S, allButtons, colourOf, colourCss, keysFor, isOperator } from "./data.js";
import { ctx } from "./keys.js";

const SPEEDS = [["slow", "Slow"], ["normal", "Normal"], ["fast", "Fast"]];
const speedOf = (a) => (a < 0.75 ? "slow" : a > 1.5 ? "fast" : "normal");
const showKeys = () => isMac && !matchMedia("(pointer: coarse)").matches;

/** opts.tall: touch-sized controls. opts.titleTag: heading element for the section. */
export function movingSection({ tall = false, titleTag = "h2" } = {}) {
  const found = allButtons().filter(({ b }) => b.kind === "moving" && (isOperator() || b.volunteer));
  const tiles = new Map();
  const grid = h("div", { class: "looks-grid", role: "group", "aria-label": "Moving looks" }, found.map(({ b, page, slot }) => {
    const bars = (b.swatch || []).map((ref) => {
      const c = colourOf(ref);
      return h("i", { style: { background: c ? colourCss(c.hex, c.white) : "var(--s3)" } });
    });
    const glyph = b.effects.length ? S().templates[b.effects[0].template].glyph : null;
    const inRow2 = slot >= 8 && slot < 16 && page === ctx.page;
    const key = inRow2 && showKeys() ? keysFor("btn_r2_" + (slot - 7))[0] : null;
    const t = h("button", { type: "button", class: "look-tile", "aria-pressed": "false", title: `${b.name}. Press again to stop.`, onclick: () => cmd("live.press", { id: b.id }).catch(failure) },
      h("span", { class: "bars", "aria-hidden": "true" }, bars),
      h("span", { class: "tile-foot" }, h("span", { class: "tile-name" }, b.name), glyph ? icon(glyph, 20) : null, key ? keycap(prettyKey(key)) : null));
    tiles.set(b.id, t);
    return t;
  }));
  const status = h("p", { class: "muted", "aria-live": "polite", style: { margin: 0 } });
  const speed = segmented({ label: "Speed of moving looks", size: tall ? "tall" : undefined, value: "normal", options: SPEEDS.map(([value, label]) => ({ value, label })),
    onSelect: (v) => cmd("moving.speed", { value: v }).catch(failure) });
  const stop = h("button", { type: "button", class: "btn big-btn", onclick: () => cmd("moving.stop").catch(failure) }, "Stop moving");
  const caption = h("span", { class: "small muted" });
  const el = h("section", { class: "stack moving-section", "aria-label": "Moving looks" },
    h("div", { class: "row spread wrap" }, h(titleTag, { style: { fontSize: tall ? "" : "17px" } }, "Moving looks"), status),
    found.length ? grid : h("p", { class: "muted" }, "No moving looks are marked for volunteers. An operator can turn that on for a button on the Live screen."),
    h("div", { class: "row wrap moving-bar" },
      h("label", { class: "row" }, h("span", { class: "small" }, "Speed"), speed),
      h("div", { class: "row" }, stop, caption)));
  return {
    el,
    update(live) {
      const names = [];
      for (const [id, t] of tiles) {
        const st = live.pbs[id];
        const on = !!(st && !st.releasing && st.w > 0.5);
        t.classList.toggle("active", on);
        t.setAttribute("aria-pressed", on);
        if (on) names.push(t.querySelector(".tile-name").textContent);
      }
      status.textContent = names.length ? `Moving now: ${names.join(", ")}.` : live.moving.length ? "A moving button from the Live screen is on." : "Nothing is moving. The static look is showing.";
      stop.disabled = !live.moving.length;
      caption.textContent = `Fades out over ${live.tr.transition === 0 ? "no time" : live.tr.transition + " s"}`;
      speed.set(speedOf(live.speed_a));
    },
  };
}
