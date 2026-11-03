// Follow: turn a ProPresenter NDI picture into light colours. Follow is a playback, so it mixes like any other.
import { cmd } from "../api.js";
import { h, slider, segmented, toggle, failure, emptyState, pct } from "../ui.js";
import { S, L, colourCss, rgbToHex } from "../data.js";

const ZONES = [["Left band", ["l1", "l2", "l3"], [0, 0, 1 / 6, 1]], ["Right band", ["r1", "r2", "r3"], [5 / 6, 0, 1, 1]], ["Top columns", ["c1", "c2", "c3", "c4", "c5", "c6", "c7", "c8"], [0, 0, 1, 1 / 3]], ["Bottom strip", ["u1", "u2", "u3", "u4", "u5"], [0, 2 / 3, 1, 1]]];
const LABELS = { Left: "L1 to L3", Right: "R1 to R3" };

export function mount(root) {
  const rt = S().follow_runtime;
  const cfg0 = L().follow.cfg;
  const set = (patch) => cmd("follow.set", patch).catch(failure);
  const msg = h("p", { role: "status" });
  const enabled = toggle({ label: "Follow screen", checked: cfg0.enabled, onChange: (v) => set({ enabled: v }) });
  const source = h("select", { class: "input", "aria-label": "NDI source", onchange: () => set({ source: source.value }) });
  const refresh = h("button", { type: "button", class: "btn", onclick: () => cmd("follow.refresh").catch(failure) }, "Look again");
  const owns = ["centre", "sides", "floor"].map((g) => ({ g, el: toggle({ label: `Owns ${g}`, checked: cfg0.owns.includes(g), onChange: () => set({ owns: owns.filter((o) => o.el.checked).map((o) => o.g) }) }) }));
  const pri = segmented({ label: "Priority", value: cfg0.priority, options: ["base", "normal", "high"].map((v) => ({ value: v, label: v[0].toUpperCase() + v.slice(1) })), onSelect: (v) => set({ priority: v }) });
  const resp = slider({ label: "Response", min: 2, max: 100, value: cfg0.response_s * 10, fmt: (v) => (v / 10).toFixed(1) + " s", onChange: (v) => set({ response_s: v / 10 }) });
  const str = slider({ label: "Colour strength", min: 0, max: 100, value: cfg0.strength * 100, fmt: (v) => v + "%", onChange: (v) => set({ strength: v / 100 }) });
  const igW = toggle({ label: "Ignore white text", checked: cfg0.ignore_white < 1, onChange: (v) => set({ ignore_white: v ? 0.88 : 1.0 }) });
  const igB = toggle({ label: "Ignore black", checked: cfg0.ignore_black > 0, onChange: (v) => set({ ignore_black: v ? 0.08 : 0.0 }) });
  const bright = segmented({ label: "Brightness", value: cfg0.brightness, options: [{ value: "fixed", label: "Fixed" }, { value: "follow", label: "Follow screen" }], onSelect: (v) => set({ brightness: v }) });
  const lvl = slider({ label: "Fixed brightness", min: 0, max: 100, value: cfg0.fixed_level * 100, fmt: (v) => v + "%", onChange: (v) => set({ fixed_level: v / 100 }) });
  const row = (l, c) => h("div", { class: "row spread" }, h("span", null, l), c);

  const img = h("img", { alt: "What Lumen sees from the NDI source, shrunk", hidden: true });
  const zoneEls = ZONES.map(([name, pars, [l, t, r, b]]) => h("div", { class: "zone", style: { left: l * 100 + "%", top: t * 100 + "%", width: (r - l) * 100 + "%", height: (b - t) * 100 + "%" } }, name));
  const prev = h("div", { class: "prev-wrap" }, img, zoneEls, h("div", { class: "empty", style: { position: "absolute", inset: 0 } }));
  const swRows = ZONES.map(([name, pars]) => ({ name, pars, sw: h("span", { class: "lens", style: { width: "16px", height: "16px", display: "inline-block" } }), txt: h("span", { class: "small" }) }));

  const ndiBox = rt.available
    ? h("p", { class: "small" }, `NDI runtime found${rt.version ? " (" + rt.version + ")" : ""}.`)
    : h("div", { class: "outcard bad" }, h("strong", null, "NDI runtime not found, install NDI Tools from ndi.video"), h("p", { class: "small" }, "Then start Lumen again. The built-in test pattern below still works."));

  root.append(h("div", { class: "cols follow" },
    h("div", { class: "insp", style: { borderRight: "1px solid var(--sep)" } },
      h("h2", { style: { fontSize: "17px" } }, "Follow screen"),
      ndiBox, row("Follow screen", enabled), msg,
      h("div", { class: "field" }, h("span", { class: "flabel" }, "Source"), h("div", { class: "row" }, source, refresh)),
      h("div", { class: "field" }, h("span", { class: "flabel" }, "Owns"), h("div", { class: "row wrap" }, owns.map((o) => h("label", { class: "row" }, o.el, o.g[0].toUpperCase() + o.g.slice(1))))),
      h("div", { class: "field" }, h("span", { class: "flabel" }, "Priority"), pri),
      h("div", { class: "field" }, h("span", { class: "flabel" }, "Response"), resp.el),
      h("div", { class: "field" }, h("span", { class: "flabel" }, "Colour strength"), str.el),
      row("Ignore white text", igW), row("Ignore black", igB),
      h("div", { class: "field" }, h("span", { class: "flabel" }, "Brightness"), bright, lvl.el)),
    h("div", { class: "insp" }, prev,
      h("div", { class: "stack" }, swRows.map((r) => h("div", { class: "row" }, r.sw, h("strong", null, r.name), r.txt))))));

  let lastSources = "", shown = 0;
  return {
    update(live) {
      const f = live.follow;
      const names = f.sources;
      const key = names.join("|") + f.cfg.source;
      if (key !== lastSources && document.activeElement !== source) {
        lastSources = key;
        source.replaceChildren(h("option", { value: "" }, "Choose a source"), ...names.map((n) => h("option", { value: n, selected: n === f.cfg.source }, n)));
        if (f.cfg.source && !names.includes(f.cfg.source)) source.append(h("option", { value: f.cfg.source, selected: true }, f.cfg.source + " (not found)"));
      }
      enabled.checked = f.cfg.enabled;
      const bad = ["lost", "error", "unavailable"].includes(f.state);
      msg.className = bad ? "accent-t" : "small";
      msg.textContent = f.state === "off" ? "Off. Lights are not following the screen." : f.message || f.state;
      const only = names.length <= 1;
      const empty = prev.lastChild;
      empty.replaceChildren();
      if (f.has_picture && f.cfg.enabled) { empty.hidden = true; img.hidden = false; if (performance.now() - shown > 300) { shown = performance.now(); img.src = `/api/follow/thumb.png?t=${Date.now()}`; } }
      else {
        img.hidden = true; empty.hidden = false;
        empty.append(h("p", { class: "empty-title" }, f.cfg.enabled ? "Waiting for a picture" : "Follow screen is off"),
          h("p", { class: "empty-body" }, only && rt.available ? "No NDI source found. Check ProPresenter's NDI output is on and on this network." : "Choose a source and turn Follow screen on to see what Lumen sees."));
      }
      for (const r of swRows) {
        const v = live.vals[r.pars[0]];
        r.sw.style.background = colourCss(rgbToHex(v[1], v[2], v[3]), v[4]);
        r.txt.textContent = `${r.pars.map((p) => p.toUpperCase()).join(", ")}  ${rgbToHex(v[1], v[2], v[3])}`;
      }
    },
  };
}
