// Read-only helpers over the state document the server sends.
import { store } from "./api.js";

export const S = () => store.state;
export const L = () => store.live;
export const isOperator = () => store.role === "operator";

export function colourOf(ref) {
  if (!ref) return null;
  if (ref.palette) {
    const p = S().palettes.colour.find((c) => c.id === ref.palette);
    return p ? { hex: p.hex, white: p.white, name: p.name } : null;
  }
  return { hex: ref.hex, white: ref.white || 0 };
}
export const group = (id) => S().groups.find((g) => g.id === id);
export const parName = (id) => S().rig.pars.find((p) => p.id === id)?.name || id;
export const unitOf = (par) => S().rig.units.find((u) => u.pars.includes(par));
export const allButtons = () => S().pages.flatMap((p) => p.slots.map((b, i) => (b ? { b, page: p.id, slot: i } : null)).filter(Boolean));
export const findButton = (id) => allButtons().find((x) => x.b.id === id);
export const look = (id) => S().palettes.looks.find((l) => l.id === id);
export const mainCuelist = () => S().cuelists.find((c) => c.id === S().main_cuelist) || S().cuelists[0];
export const frameOf = (b) => S().frames.find((f) => f.id === b.frame);

/** {par: hex} for the lights a button, cue or look touches, filled with the colour it records. */
export function ownedOf(def) {
  const out = new Map();
  const GREY = "#aeaeb2";
  const take = (b) => {
    const c = colourOf(b.colour);
    for (const p of b.pars || []) out.set(p, c ? c.hex : out.get(p) || GREY);
  };
  for (const it of def.items || []) {
    if (it.look) { const l = look(it.look); (l ? l.blocks : []).forEach(take); } else take(it);
  }
  for (const fx of def.effects || []) {
    const c = colourOf((fx.params.colours || [])[0]);
    for (const p of fx.targets) out.set(p, fx.params && c && S().templates[fx.template].kind === "colour" ? c.hex : out.get(p) || GREY);
  }
  return out;
}

export function describeBlock(b) {
  const c = colourOf(b.colour);
  const inten = b.intensity == null ? null : typeof b.intensity === "object" ? (S().palettes.intensity.find((p) => p.id === b.intensity.palette) || {}).name : Math.round(b.intensity * 100) + "%";
  const label = groupLabel(b.pars);
  return `${label}${c ? " · " + (c.name || c.hex) : ""}${inten ? " · " + inten : ""}`;
}
export function groupLabel(pars) {
  const set = new Set(pars);
  const g = S().groups.find((g) => g.pars.length === set.size && g.pars.every((p) => set.has(p)));
  return g ? g.name : `${set.size} light${set.size === 1 ? "" : "s"}`;
}

export function keysFor(action) {
  const custom = S().settings.keys[action];
  if (custom) return custom;
  return (S().key_actions.find((a) => a.id === action) || { keys: [] }).keys;
}

export function colourCss(hex, white = 0) {
  // Show warm-white palettes with their white LED mixed in so a swatch looks like the light.
  if (!white) return hex;
  const n = parseInt(hex.slice(1), 16);
  const m = (c, t) => Math.min(255, Math.round(c + white * t * 255));
  return `rgb(${m(n >> 16, 1)},${m((n >> 8) & 255, 0.96)},${m(n & 255, 0.9)})`;
}
export const hexToRgb = (hex) => { const n = parseInt(hex.slice(1), 16); return [(n >> 16) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255]; };
export const rgbToHex = (r, g, b) => "#" + [r, g, b].map((v) => Math.round(Math.max(0, Math.min(1, v)) * 255).toString(16).padStart(2, "0")).join("");
