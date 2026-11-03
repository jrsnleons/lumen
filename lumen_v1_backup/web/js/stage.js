// Plan-view style diagram of the stage. Every fixture is drawn where it stands and filled with the
// colour it is showing right now. Groups that have no individual fixtures yet are drawn as their lights.
import { svg } from "./ui.js";
import { glow } from "./color.js";

const X = (x) => 30 + x * 580;
const Y = (y) => 24 + y * 238;

export function createStage() {
  const root = svg("svg", { class: "stage", viewBox: "0 0 640 310", role: "img", "aria-label": "Stage diagram showing the live colour of each light" });
  const defs = svg("defs", {}, svg("filter", { id: "spill", x: "-30%", y: "-30%", width: "160%", height: "160%" }, svg("feGaussianBlur", { stdDeviation: "16" })));
  defs.append(svg("clipPath", { id: "wallclip" }, svg("rect", { x: 110, y: 78, width: 420, height: 170, rx: 10 })));
  root.append(defs);
  const dyn = svg("g");
  root.append(dyn);
  let parts = new Map();   // unit id -> { dots: [], washes: [] }
  let key = "";

  function build(units) {
    const k = JSON.stringify(units.map((u) => [u.id, u.group, u.pts, u.name, u.address]));
    if (k === key) return;
    key = k;
    parts = new Map();
    const wall = svg("rect", { x: 110, y: 78, width: 420, height: 170, rx: 10, fill: "var(--fill-3)" });
    const washInner = svg("g", { filter: "url(#spill)" });
    const washes = svg("g", { "clip-path": "url(#wallclip)" }, washInner);
    const floor = svg("rect", { x: 90, y: 248, width: 460, height: 34, rx: 8, fill: "var(--fill-2)" });
    const lines = svg("g");
    const dots = svg("g");
    lines.append(svg("line", { x1: 120, y1: 41, x2: 520, y2: 41, stroke: "var(--label-2)", "stroke-width": 2, opacity: 0.5 }));
    for (const x of [47, 593]) lines.append(svg("line", { x1: x, y1: 78, x2: x, y2: 232, stroke: "var(--label-2)", "stroke-width": 2, opacity: 0.5 }));
    for (const u of units) {
      const rec = { dots: [], washes: [] };
      for (const [x, y] of u.pts) {
        if (u.group === "floor") {
          const w = svg("ellipse", { cx: X(x), cy: Y(y) + 3, rx: 44, ry: 84, class: "pxl dead", "fill-opacity": 0.85 });
          washInner.append(w);
          rec.washes.push(w);
        }
        const c = svg("circle", { cx: X(x), cy: Y(y), r: u.pts.length > 4 || u.group === "center" ? 13 : 14, class: "pxl dead" }, svg("title", {}, `${u.name}, address ${u.address}`));
        dots.append(c);
        rec.dots.push(c);
      }
      parts.set(u.id, rec);
    }
    const labels = [
      svg("text", { x: 320, y: 68, "text-anchor": "middle" }, "Centre truss"),
      svg("text", { x: 320, y: 270, "text-anchor": "middle" }, "Floor uplights wash the back wall"),
      svg("text", { x: 47, y: 262, "text-anchor": "middle" }, "Left"),
      svg("text", { x: 593, y: 262, "text-anchor": "middle" }, "Right"),
    ];
    dyn.replaceChildren(wall, washes, floor, lines, dots, ...labels);
  }

  function update(live) {
    for (const u of live.units || []) {
      const rec = parts.get(u.id);
      if (!rec) continue;
      const col = glow(u.shown, u.lit);
      for (const el of [...rec.dots, ...rec.washes]) {
        if (col) { el.classList.remove("dead"); el.style.fill = col; }
        else { el.classList.add("dead"); el.style.fill = ""; }
      }
    }
  }
  return { el: root, build, update };
}
