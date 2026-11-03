// Colour maths and the hue/saturation wheel.
import { h } from "./ui.js";

export function hsvToRgb(h_, s, v) {
  h_ = ((h_ % 1) + 1) % 1 * 6;
  const i = Math.floor(h_), f = h_ - i;
  const p = v * (1 - s), q = v * (1 - s * f), t = v * (1 - s * (1 - f));
  return [[v, t, p], [q, v, p], [p, v, t], [p, q, v], [t, p, v], [v, p, q]][i % 6];
}
export function rgbToHsv(r, g, b) {
  const max = Math.max(r, g, b), min = Math.min(r, g, b), d = max - min;
  let hh = 0;
  if (d) {
    if (max === r) hh = ((g - b) / d) % 6; else if (max === g) hh = (b - r) / d + 2; else hh = (r - g) / d + 4;
    hh /= 6; if (hh < 0) hh += 1;
  }
  return [hh, max ? d / max : 0, max];
}
export function hexToRgb(hex) {
  const m = /^#?([0-9a-f]{6})$/i.exec(hex || "");
  if (!m) return [0, 0, 0];
  const n = parseInt(m[1], 16);
  return [(n >> 16 & 255) / 255, (n >> 8 & 255) / 255, (n & 255) / 255];
}
export function rgbToHex(r, g, b) {
  const c = (x) => Math.round(Math.min(1, Math.max(0, x)) * 255).toString(16).padStart(2, "0");
  return `#${c(r)}${c(g)}${c(b)}`;
}
export function hsvToHex(hh, s, v) { return rgbToHex(...hsvToRgb(hh, s, v)); }

/** What a lit group looks like on screen: dim colours toward the dark surface, never pure black when on. */
export function glow(hex, lit) {
  if (lit < 0.01) return null;
  const [r, g, b] = hexToRgb(hex);
  const k = Math.pow(lit, 0.6);
  return rgbToHex(r * k, g * k, b * k);
}

/** Hue/saturation wheel. Brightness is a separate slider, so the wheel is always at full value. */
export function wheel({ label, hex = "#ffffff", onInput }) {
  const size = 220;
  const canvas = h("canvas", { width: size * 2, height: size * 2, "aria-hidden": "true" });
  const ctx = canvas.getContext("2d");
  const img = ctx.createImageData(size * 2, size * 2);
  const R = size;
  for (let y = 0; y < size * 2; y++) {
    for (let x = 0; x < size * 2; x++) {
      const dx = x - R + 0.5, dy = y - R + 0.5, d = Math.hypot(dx, dy), o = (y * size * 2 + x) * 4;
      if (d > R) { img.data[o + 3] = 0; continue; }
      const [r, g, b] = hsvToRgb(Math.atan2(dy, dx) / (2 * Math.PI), Math.min(1, d / (R * 0.98)), 1);
      img.data[o] = r * 255; img.data[o + 1] = g * 255; img.data[o + 2] = b * 255;
      img.data[o + 3] = d > R - 1.5 ? 140 : 255;
    }
  }
  ctx.putImageData(img, 0, 0);
  const dot = h("div", { class: "dot" });
  const el = h("div", { class: "wheel", role: "slider", tabindex: "0", "aria-label": `${label}, colour wheel. Arrow keys change the colour, Shift with arrows changes how strong it is.`, "aria-valuetext": hex }, canvas, dot);
  const api = { el, dragging: false, hsv: rgbToHsv(...hexToRgb(hex)) };
  const place = () => {
    const [hh, s] = api.hsv, ang = hh * 2 * Math.PI;
    dot.style.left = `${50 + Math.cos(ang) * s * 49}%`;
    dot.style.top = `${50 + Math.sin(ang) * s * 49}%`;
    dot.style.background = hsvToHex(hh, s, 1);
    el.setAttribute("aria-valuetext", hsvToHex(hh, s, 1));
  };
  const fromPointer = (ev) => {
    const r = el.getBoundingClientRect();
    const dx = (ev.clientX - r.left) / r.width * 2 - 1, dy = (ev.clientY - r.top) / r.height * 2 - 1;
    api.hsv = [Math.atan2(dy, dx) / (2 * Math.PI), Math.min(1, Math.hypot(dx, dy) / 0.98), 1];
    place(); onInput(hsvToHex(...api.hsv));
  };
  el.addEventListener("pointerdown", (e) => { api.dragging = true; el.setPointerCapture(e.pointerId); fromPointer(e); });
  el.addEventListener("pointermove", (e) => { if (api.dragging) fromPointer(e); });
  const end = () => { setTimeout(() => { api.dragging = false; }, 250); };
  el.addEventListener("pointerup", end); el.addEventListener("pointercancel", end);
  el.addEventListener("keydown", (e) => {
    const k = e.key, step = 0.02;
    if (!["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(k)) return;
    e.preventDefault();
    const dir = (k === "ArrowRight" || k === "ArrowUp") ? 1 : -1;
    if (e.shiftKey) api.hsv[1] = Math.min(1, Math.max(0, api.hsv[1] + dir * 0.05));
    else api.hsv[0] = ((api.hsv[0] + dir * step) % 1 + 1) % 1;
    api.hsv[2] = 1; place(); onInput(hsvToHex(...api.hsv));
  });
  api.set = (hexv) => { if (api.dragging) return; const [r, g, b] = hexToRgb(hexv); const hsv = rgbToHsv(r, g, b); if (hsv[1] > 0.02 || api.hsv[1] < 0.02) api.hsv = [hsv[1] < 0.02 ? api.hsv[0] : hsv[0], hsv[1], 1]; place(); };
  place();
  return api;
}
