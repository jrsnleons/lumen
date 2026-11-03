// The Lens motif: a circle with a thin ring, filled with the light's live colour scaled by brightness.
import { cmd } from "./api.js";
import { h } from "./ui.js";
import { S, L, parName } from "./data.js";
import { failure } from "./ui.js";

const SECTIONS = [["C", "Centre truss"], ["L", "Left"], ["R", "Right"], ["U", "Floor"]];

export function paintLens(el, par, live = L()) {
  const l = live && live.lens && live.lens[par];
  if (!l) return;
  const [hex, level] = l;
  el.style.setProperty("--lens", level < 0.02 ? "transparent" : hex);
  el.classList.toggle("dark", level < 0.02);
}

/** One 6 px lens per light, grouped C | L R | U, hollow where the button owns nothing. */
export function lensStrip(owned, { grouped } = {}) {
  const mode = S().rig.mode;
  const strip = h("span", { class: "strip", "aria-hidden": "true" });
  const make = (hex) => h("i", { class: "sl" + (hex ? " on" : ""), style: hex ? { background: hex } : null });
  if (grouped ?? mode === "grouped") {
    const sets = [["c1"], ["l1"], ["u1"]];
    for (const [i, rep] of sets.entries()) {
      const members = S().rig.units[i] ? S().rig.units[i].pars : [rep];
      const hex = members.map((p) => owned.get(p)).find(Boolean);
      strip.append(make(hex));
      if (i < 2) strip.append(h("b", { class: "gap" }));
    }
    return strip;
  }
  let lastSec = null;
  for (const p of S().rig.pars) {
    const sec = p.section === "R" ? "L" : p.section;
    if (lastSec && sec !== lastSec) strip.append(h("b", { class: "gap" }));
    lastSec = sec;
    strip.append(make(owned.get(p.id)));
  }
  return strip;
}

/** The stage drawing. Click selects, Shift+click ranges, Cmd/Ctrl+click toggles, drag draws a marquee. */
export function stage({ numbered = false, readonly = false, tall = false } = {}) {
  const pars = S().rig.pars;
  const grouped = S().rig.mode === "grouped";
  const el = h("div", { class: "stage" + (tall ? " tall" : ""), role: "group", "aria-label": "Stage: lights as seen from the audience" });
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", "stage-links"); svg.setAttribute("viewBox", "0 0 100 100"); svg.setAttribute("preserveAspectRatio", "none");
  el.append(svg);
  if (grouped) {
    for (const u of S().rig.units) {
      for (const sec of ["C", "L", "R", "U"]) {
        const pts = u.pars.map((p) => pars.find((x) => x.id === p)).filter((p) => p.section === sec);
        if (pts.length < 2) continue;
        const line = document.createElementNS("http://www.w3.org/2000/svg", "polyline");
        line.setAttribute("points", pts.map((p) => `${p.x * 100},${p.y * 100}`).join(" "));
        line.setAttribute("class", "stage-bar"); line.setAttribute("vector-effect", "non-scaling-stroke");
        svg.append(line);
      }
    }
  }
  const lenses = new Map();
  let anchor = null;
  for (const p of pars) {
    const b = h("button", { type: "button", class: "lens big", style: { left: p.x * 100 + "%", top: p.y * 100 + "%" }, "data-par": p.id, "aria-pressed": "false",
      "aria-label": parName(p.id) + (grouped ? " (linked to its group)" : ""), disabled: readonly || null,
      onclick: (e) => {
        const idx = pars.findIndex((x) => x.id === p.id);
        let mode = "set", list = [p.id];
        if (e.shiftKey && anchor != null) { const [a, z] = [Math.min(anchor, idx), Math.max(anchor, idx)]; list = pars.slice(a, z + 1).map((x) => x.id); mode = "set"; }
        else if (e.metaKey || e.ctrlKey) mode = "toggle";
        if (!e.shiftKey) anchor = idx;
        cmd("select", { pars: list, mode }).catch(failure);
      } }, h("span", { class: "lens-num" }));
    lenses.set(p.id, b);
    el.append(b);
  }
  const caps = grouped ? [["Centre", 50, 24], ["Sides", 50, 52], ["Floor", 50, 78]] : [["Centre truss", 50, 24], ["Left", 13, 52], ["Right", 87, 52], ["Floor", 50, 78]];
  for (const [t, x, y] of caps) el.append(h("span", { class: "cap", style: { left: x + "%", top: y + "%" } }, t));

  if (!readonly) {
    const box = h("div", { class: "marquee", hidden: true });
    el.append(box);
    let start = null;
    el.addEventListener("pointerdown", (e) => {
      if (e.target.closest(".lens") || e.button !== 0) return;
      const r = el.getBoundingClientRect();
      start = { x: e.clientX, y: e.clientY, r };
      el.setPointerCapture(e.pointerId);
    });
    el.addEventListener("pointermove", (e) => {
      if (!start) return;
      const x0 = Math.min(start.x, e.clientX), y0 = Math.min(start.y, e.clientY), x1 = Math.max(start.x, e.clientX), y1 = Math.max(start.y, e.clientY);
      if (x1 - x0 + y1 - y0 < 6) return;
      box.hidden = false;
      Object.assign(box.style, { left: x0 - start.r.left + "px", top: y0 - start.r.top + "px", width: x1 - x0 + "px", height: y1 - y0 + "px" });
    });
    el.addEventListener("pointerup", (e) => {
      if (!start) return;
      const x0 = Math.min(start.x, e.clientX), y0 = Math.min(start.y, e.clientY), x1 = Math.max(start.x, e.clientX), y1 = Math.max(start.y, e.clientY);
      const was = !box.hidden;
      box.hidden = true; start = null;
      if (!was) { cmd("select.clear").catch(() => {}); return; }
      const hit = [...lenses].filter(([, b]) => { const r = b.getBoundingClientRect(); const cx = r.left + r.width / 2, cy = r.top + r.height / 2; return cx >= x0 && cx <= x1 && cy >= y0 && cy <= y1; }).map(([id]) => id);
      cmd("select", { pars: hit, mode: e.shiftKey ? "add" : "set" }).catch(failure);
    });
  }

  function update(live = L()) {
    const sel = (live && live.selection) || [];
    for (const [id, b] of lenses) {
      paintLens(b, id, live);
      const i = sel.indexOf(id);
      b.classList.toggle("selected", i >= 0);
      b.setAttribute("aria-pressed", String(i >= 0));
      if (numbered) b.firstChild.textContent = i >= 0 ? i + 1 : "";
    }
  }
  update();
  return { el, update, lenses };
}
