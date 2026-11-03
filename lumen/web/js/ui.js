// Small DOM helpers, icons, sheets, popovers and toasts shared by every screen.
import { computePosition, flip, shift, offset, autoUpdate } from "../vendor/floating-ui-dom.js";
import { onError } from "./api.js";

export function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2).toLowerCase(), v);
    else if (k === "class") el.className = v;
    else if (k === "style" && typeof v === "object") Object.assign(el.style, v);
    else if (k in el && !k.includes("-") && k !== "list") el[k] = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  add(el, kids);
  return el;
}
function add(el, kids) {
  for (const k of kids.flat(Infinity)) {
    if (k == null || k === false) continue;
    el.append(k.nodeType ? k : document.createTextNode(String(k)));
  }
}
export const clear = (el) => { el.replaceChildren(); return el; };
export const $ = (sel, root = document) => root.querySelector(sel);

// Hand-drawn 16 px stroke icons. Each one draws what the control does.
const ICONS = {
  lens: '<circle cx="8" cy="8" r="5.5"/><circle cx="8" cy="8" r="2" fill="currentColor" stroke="none"/>',
  link: '<path d="M6.5 9.5l3-3M5 8L3.6 9.4a2.4 2.4 0 003.4 3.4L8.4 11.4M11 8l1.4-1.4A2.4 2.4 0 009 3.2L7.6 4.6"/>',
  lock: '<rect x="3.5" y="7" width="9" height="6.5" rx="1.5"/><path d="M5.5 7V5.5a2.5 2.5 0 015 0V7"/>',
  unlock: '<rect x="3.5" y="7" width="9" height="6.5" rx="1.5"/><path d="M5.5 7V5.5a2.5 2.5 0 014.8-1"/>',
  tap: '<path d="M8 2v6M5 5.5L8 8.5l3-3M3 11.5h10"/>',
  record: '<circle cx="8" cy="8" r="4.5"/><circle cx="8" cy="8" r="2" fill="currentColor" stroke="none"/>',
  sine: '<path d="M1.5 8c2-6 3.5-6 5 0s3 6 5 0"/>',
  chase: '<circle cx="3" cy="8" r="1.5"/><circle cx="8" cy="8" r="1.5"/><circle cx="13" cy="8" r="1.5" fill="currentColor"/>',
  sparkle: '<path d="M4 4v2M3 5h2M11 3v3M9.5 4.5h3M8 9v4M6 11h4"/>',
  strobe: '<path d="M2 11V5M5 11V5M8 11V5M11 11V5M14 11V5" stroke-dasharray="1.5 2.5"/>',
  curve: '<path d="M2 13C7 13 9 3 14 3"/>',
  wave: '<path d="M1.5 8c1.5-4 3-4 4.500 0s3 4 4.500 0 2-3 3-2"/>',
  cycle: '<path d="M13 8a5 5 0 01-9 3M3 8a5 5 0 019-3M12 2.500v2.500H9.500M4 13.500V11h2.500"/>',
  rainbow: '<path d="M2 12a6 6 0 0112 0M4.500 12a3.500 3.500 0 017 0"/>',
  plus: '<path d="M8 3v10M3 8h10"/>',
  close: '<path d="M4 4l8 8M12 4l-8 8"/>',
  check: '<path d="M3 8.500l3.500 3.500L13 4.500"/>',
  help: '<path d="M6 6.200a2 2 0 113 1.700c-.7.500-1 .9-1 1.600M8 12v.1"/>',
  drag: '<path d="M6 4h.01M10 4h.01M6 8h.01M10 8h.01M6 12h.01M10 12h.01" stroke-width="2.500"/>',
  trash: '<path d="M3.500 5h9M6.500 5V3.500h3V5M5 5l.5 8h5l.5-8"/>',
};
export function icon(name, size = 16) {
  const s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  s.setAttribute("viewBox", "0 0 16 16"); s.setAttribute("width", size); s.setAttribute("height", size);
  s.setAttribute("fill", "none"); s.setAttribute("stroke", "currentColor"); s.setAttribute("stroke-width", "1.4");
  s.setAttribute("stroke-linecap", "round"); s.setAttribute("stroke-linejoin", "round"); s.setAttribute("aria-hidden", "true"); s.classList.add("icon");
  s.innerHTML = ICONS[name] || "";
  return s;
}

export const isMac = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);
const KEYNAMES = { Space: "Space", Backspace: "⌫", ArrowUp: "↑", ArrowDown: "↓", ArrowLeft: "←", ArrowRight: "→", Minus: "-", Equal: "=", Slash: "/" };
export function prettyKey(binding) {
  const parts = binding.split("+");
  const key = parts.pop();
  const mods = parts.map((m) => (m === "$mod" ? (isMac ? "⌘" : "Ctrl") : m === "Shift" ? (isMac ? "⇧" : "Shift") : isMac ? "⌥" : "Alt"));
  let k = KEYNAMES[key] || key.replace(/^Digit/, "").replace(/^Key/, "");
  if (k.length === 1) k = k.toUpperCase();
  return isMac ? [...mods, k].join("") : [...mods, k].join("+");
}
export function keycap(text) { return h("kbd", { class: "keycap" }, text); }

export function toast(msg, kind = "info") {
  const t = h("div", { class: "toast " + kind }, msg);
  $("#toasts").append(t);
  setTimeout(() => t.remove(), kind === "error" ? 6000 : 2600);
}
export const failure = (e) => toast(e && e.message ? e.message : String(e), "error");
onError(failure);

export function segmented({ label, options, value, onSelect, size }) {
  const el = h("div", { class: "seg" + (size ? " " + size : ""), role: "radiogroup", "aria-label": label });
  const set = (v) => { value = v; for (const b of el.children) { const on = b.dataset.v === String(v); b.setAttribute("aria-checked", on); b.tabIndex = on ? 0 : -1; } };
  for (const o of options) {
    el.append(h("button", { type: "button", role: "radio", class: "seg-btn", "data-v": String(o.value), title: o.title,
      onclick: () => { set(o.value); onSelect && onSelect(o.value); },
      onkeydown: (e) => {
        const i = options.findIndex((x) => String(x.value) === String(value));
        const d = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
        if (!d) return;
        e.preventDefault(); e.stopPropagation();
        const n = options[(i + d + options.length) % options.length];
        set(n.value); el.querySelector(`[data-v="${n.value}"]`).focus(); onSelect && onSelect(n.value);
      } }, o.label));
  }
  el.set = set; set(value);
  return el;
}

/** A native range input with a visible value. Returns {el, set}. */
export function slider({ label, min = 0, max = 100, step = 1, value = 0, fmt, onInput, onChange, cls }) {
  const out = h("output", { class: "val" });
  const input = h("input", { type: "range", min, max, step, value, "aria-label": label, class: "range" });
  const paint = () => { out.textContent = fmt ? fmt(Number(input.value)) : input.value; input.style.setProperty("--fill", ((input.value - min) / (max - min) * 100) + "%"); };
  input.addEventListener("input", () => { paint(); onInput && onInput(Number(input.value)); });
  input.addEventListener("change", () => onChange && onChange(Number(input.value)));
  const el = h("div", { class: "slider " + (cls || "") }, input, out);
  paint();
  return { el, input, set(v) { if (document.activeElement !== input) { input.value = v; paint(); } } };
}

export function toggle({ label, checked, onChange }) {
  const input = h("input", { type: "checkbox", class: "switch", checked: !!checked, "aria-label": label, onchange: () => onChange && onChange(input.checked) });
  return input;
}

export function field(label, control, hint) {
  return h("label", { class: "field" }, h("span", { class: "flabel" }, label), control, hint && h("span", { class: "hint" }, hint));
}

// ----- sheets: modal panels with a focus trap and Escape -----------------------------------------

let sheetStack = [];
export function sheetOpen() { return sheetStack.length > 0; }
export function closeTopSheet() { const s = sheetStack[sheetStack.length - 1]; if (s) { s.close(); return true; } return false; }

export function sheet({ title, body, actions = [], width = 420, label }) {
  const prev = document.activeElement;
  const scrim = h("div", { class: "scrim", onpointerdown: (e) => { if (e.target === scrim) close(); } });
  const bar = h("div", { class: "sheet-actions" });
  const el = h("div", { class: "sheet", role: "dialog", "aria-modal": "true", "aria-label": label || title, style: { width: width + "px" } },
    h("h2", { class: "sheet-title" }, title), h("div", { class: "sheet-body" }, body), bar);
  for (const a of actions) {
    bar.append(h("button", { type: "button", class: "btn " + (a.kind || ""), onclick: async () => { if (a.onClick) { const r = await a.onClick(); if (r === false) return; } close(); } }, a.label));
  }
  scrim.append(el);
  $("#layer").append(scrim);
  const entry = { close };
  sheetStack.push(entry);
  function close() {
    sheetStack = sheetStack.filter((s) => s !== entry);
    scrim.remove();
    if (prev && prev.focus) prev.focus();
  }
  el.addEventListener("keydown", (e) => {
    if (e.key === "Escape") { e.stopPropagation(); close(); }
    if (e.key === "Tab") {
      const f = [...el.querySelectorAll("button,input,select,textarea,[tabindex]:not([tabindex='-1'])")].filter((x) => !x.disabled && x.offsetParent !== null);
      if (!f.length) return;
      const first = f[0], last = f[f.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    }
  });
  const first = el.querySelector("[autofocus]") || bar.querySelector(".btn:not(.go):not(.danger)") || bar.querySelector(".btn") || el.querySelector("input,button");
  requestAnimationFrame(() => first && first.focus());
  return { close, el };
}

/** A small popover anchored to a button. Closes on Escape or an outside click. */
export function popover(anchor, content, { placement = "bottom-start" } = {}) {
  const el = h("div", { class: "popover", role: "dialog" }, content);
  document.body.append(el);
  const stop = autoUpdate(anchor, el, () => computePosition(anchor, el, { placement, middleware: [offset(6), flip(), shift({ padding: 8 })] })
    .then(({ x, y }) => Object.assign(el.style, { left: x + "px", top: y + "px" })));
  const onDown = (e) => { if (!el.contains(e.target) && e.target !== anchor && !anchor.contains(e.target)) close(); };
  const onKey = (e) => { if (e.key === "Escape") { e.stopPropagation(); close(); anchor.focus(); } };
  setTimeout(() => document.addEventListener("pointerdown", onDown), 0);
  document.addEventListener("keydown", onKey, true);
  function close() { stop(); el.remove(); document.removeEventListener("pointerdown", onDown); document.removeEventListener("keydown", onKey, true); }
  const f = el.querySelector("button,input"); f && f.focus();
  return { close, el };
}

export function tooltip(el, text) { el.title = text; return el; }

export function emptyState(title, body, action) {
  return h("div", { class: "empty" }, h("p", { class: "empty-title" }, title), h("p", { class: "empty-body" }, body), action);
}

export const pct = (v) => Math.round(v * 100) + "%";
export const secs = (v) => (v === 0 ? "Instant" : `${+(+v).toFixed(2)} s`);
