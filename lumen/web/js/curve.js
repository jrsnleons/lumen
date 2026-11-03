// Fade curve picker: six named curves plus a two-handle bezier editor drawn with bezier-easing.
import BezierEasing from "../vendor/bezier-easing.js";
import { h, segmented } from "./ui.js";

const NAMED = {
  linear: [0, 0, 1, 1], smooth: [0.42, 0, 0.58, 1], ease_in: [0.42, 0, 1, 1], ease_out: [0, 0, 0.58, 1],
};
const LABELS = { linear: "Linear", smooth: "Smooth", ease_in: "Ease in", ease_out: "Ease out", snap_start: "Snap at start", snap_end: "Snap at end", bezier: "Custom" };

function fnFor(curve) {
  if (Array.isArray(curve)) return BezierEasing(...curve);
  if (curve === "snap_start") return (x) => (x > 0 ? 1 : 0);
  if (curve === "snap_end") return (x) => (x >= 1 ? 1 : 0);
  return BezierEasing(...(NAMED[curve] || NAMED.linear));
}

/** value: curve name or [x1,y1,x2,y2]. onChange(curve) fires on every change. */
export function curveEditor({ value, onChange, size = [200, 120] }) {
  const [W, H] = size, pad = 10;
  let cur = value || "linear";
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`); svg.setAttribute("width", W); svg.setAttribute("height", H); svg.setAttribute("class", "curve-box");
  svg.setAttribute("role", "img"); svg.setAttribute("aria-label", "Fade curve preview");
  const path = document.createElementNS(ns, "path");
  path.setAttribute("fill", "none"); path.setAttribute("stroke", "currentColor"); path.setAttribute("stroke-width", "2");
  const mk = (cls) => { const c = document.createElementNS(ns, "circle"); c.setAttribute("r", 6); c.setAttribute("class", cls); c.setAttribute("fill", "var(--accent)"); c.setAttribute("tabindex", 0); c.setAttribute("role", "slider"); return c; };
  const lines = [0, 1].map(() => { const l = document.createElementNS(ns, "line"); l.setAttribute("stroke", "var(--t3)"); l.setAttribute("stroke-dasharray", "2 2"); return l; });
  const hs = [mk("hnd"), mk("hnd")];
  hs[0].setAttribute("aria-label", "Curve handle 1"); hs[1].setAttribute("aria-label", "Curve handle 2");
  svg.append(path, ...lines, ...hs);
  const X = (x) => pad + x * (W - 2 * pad), Y = (y) => H - pad - y * (H - 2 * pad);
  const pts = () => (Array.isArray(cur) ? cur : NAMED[cur] || [0.4, 0.2, 0.6, 0.8]);

  function draw() {
    const f = fnFor(cur);
    let d = "";
    for (let i = 0; i <= 40; i++) d += (i ? "L" : "M") + X(i / 40).toFixed(1) + "," + Y(f(i / 40)).toFixed(1);
    path.setAttribute("d", d);
    const [x1, y1, x2, y2] = pts();
    const bez = Array.isArray(cur) || NAMED[cur];
    hs.forEach((c, i) => { const [x, y] = i ? [x2, y2] : [x1, y1]; c.setAttribute("cx", X(x)); c.setAttribute("cy", Y(y)); c.style.display = bez ? "" : "none"; c.setAttribute("aria-valuetext", `x ${x.toFixed(2)}, y ${y.toFixed(2)}`); });
    lines[0].setAttribute("x1", X(0)); lines[0].setAttribute("y1", Y(0)); lines[0].setAttribute("x2", X(x1)); lines[0].setAttribute("y2", Y(y1));
    lines[1].setAttribute("x1", X(1)); lines[1].setAttribute("y1", Y(1)); lines[1].setAttribute("x2", X(x2)); lines[1].setAttribute("y2", Y(y2));
    lines.forEach((l) => (l.style.display = bez ? "" : "none"));
  }
  function setPoint(i, x, y) {
    const p = [...pts()];
    p[i * 2] = Math.max(0, Math.min(1, x)); p[i * 2 + 1] = Math.max(-0.5, Math.min(1.5, y));
    cur = p; draw(); sel.set("bezier"); onChange && onChange(cur);
  }
  hs.forEach((c, i) => {
    c.addEventListener("pointerdown", (e) => {
      c.setPointerCapture(e.pointerId);
      const move = (ev) => { const r = svg.getBoundingClientRect(); setPoint(i, ((ev.clientX - r.left) * (W / r.width) - pad) / (W - 2 * pad), (H - pad - (ev.clientY - r.top) * (H / r.height)) / (H - 2 * pad)); };
      const up = () => { c.removeEventListener("pointermove", move); c.removeEventListener("pointerup", up); };
      c.addEventListener("pointermove", move); c.addEventListener("pointerup", up);
    });
    c.addEventListener("keydown", (e) => {
      const d = { ArrowLeft: [-0.05, 0], ArrowRight: [0.05, 0], ArrowUp: [0, 0.05], ArrowDown: [0, -0.05] }[e.key];
      if (!d) return;
      e.preventDefault(); e.stopPropagation();
      const p = pts(); setPoint(i, p[i * 2] + d[0], p[i * 2 + 1] + d[1]);
    });
  });
  const opts = Object.keys(LABELS).map((k) => ({ value: k, label: LABELS[k] }));
  const sel = h("select", { class: "input", "aria-label": "Fade curve", onchange: () => {
    const v = sel.value;
    cur = v === "bezier" ? [0.4, 0.1, 0.6, 0.9] : v;
    draw(); onChange && onChange(cur);
  } }, opts.map((o) => h("option", { value: o.value }, o.label)));
  sel.set = (v) => { sel.value = Array.isArray(v) ? "bezier" : v; };
  sel.set(cur);
  draw();
  return { el: h("div", { class: "stack" }, sel, svg), set(v) { cur = v; sel.set(v); draw(); } };
}
export const curveLabel = (c) => (Array.isArray(c) ? "Custom" : LABELS[c] || c);
