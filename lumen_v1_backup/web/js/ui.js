// Small DOM helpers shared by the views.

export function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  if (attrs) {
    for (const [k, v] of Object.entries(attrs)) {
      if (v === false || v == null) continue;
      if (k === "class") el.className = v;
      else if (k === "style" && typeof v === "object") Object.assign(el.style, v);
      else if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2).toLowerCase(), v);
      else if (v === true) el.setAttribute(k, "");
      else el.setAttribute(k, v);
    }
  }
  for (const kid of kids.flat()) {
    if (kid == null || kid === false) continue;
    el.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  }
  return el;
}

export function svg(tag, attrs, ...kids) {
  const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs || {})) el.setAttribute(k, v);
  for (const kid of kids.flat()) if (kid) el.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  return el;
}

export function toast(msg) {
  const box = document.getElementById("toasts");
  const t = h("div", { class: "toast" }, msg);
  box.append(t);
  setTimeout(() => t.remove(), 4200);
}

export function failure(err) { toast(err && err.message ? err.message : "That didn't work."); }

/** Range slider styled as a filled bar. Returns { el, set(value), dragging }. */
export function slider({ min = 0, max = 100, step = 1, value = 0, label, onInput, onChange, disabled = false }) {
  const input = h("input", { class: "slider", type: "range", min, max, step, value, "aria-label": label, disabled });
  const api = { el: input, dragging: false };
  const paint = () => input.style.setProperty("--pct", `${((input.value - min) / (max - min)) * 100}%`);
  paint();
  input.addEventListener("pointerdown", () => { api.dragging = true; });
  const up = () => { setTimeout(() => { api.dragging = false; }, 250); };
  input.addEventListener("pointerup", up);
  input.addEventListener("pointercancel", up);
  input.addEventListener("input", () => { paint(); api.dragging = true; onInput && onInput(Number(input.value)); clearTimeout(api.t); api.t = setTimeout(up, 600); });
  input.addEventListener("change", () => onChange && onChange(Number(input.value)));
  api.set = (v) => { if (api.dragging) return; input.value = v; paint(); };
  api.disable = (d) => { input.disabled = d; };
  return api;
}

export function switchEl({ label, checked, onToggle }) {
  const b = h("button", { class: "switch", type: "button", role: "switch", "aria-checked": String(!!checked), "aria-label": label });
  b.addEventListener("click", () => onToggle(b.getAttribute("aria-checked") !== "true"));
  b.set = (v) => b.setAttribute("aria-checked", String(!!v));
  return b;
}

/** iOS-style segmented control. options: [{value, label}] */
export function segmented({ label, options, value, onSelect }) {
  const wrap = h("div", { class: "seg", role: "radiogroup", "aria-label": label });
  const btns = options.map((o) => {
    const b = h("button", { type: "button", role: "radio", "aria-checked": String(o.value === value) }, o.label);
    b.addEventListener("click", () => onSelect(o.value));
    return b;
  });
  wrap.append(...btns);
  wrap.addEventListener("keydown", (e) => {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    const i = btns.findIndex((b) => b === document.activeElement);
    if (i < 0) return;
    const j = (i + (e.key === "ArrowRight" ? 1 : -1) + btns.length) % btns.length;
    btns[j].focus(); btns[j].click(); e.preventDefault();
  });
  wrap.set = (v) => btns.forEach((b, i) => b.setAttribute("aria-checked", String(options[i].value === v)));
  return wrap;
}

function dialogBase(build) {
  return new Promise((resolve) => {
    const dlg = h("dialog");
    const close = (val) => { dlg.close(); dlg.remove(); resolve(val); };
    dlg.addEventListener("cancel", (e) => { e.preventDefault(); close(null); });
    dlg.append(build(close));
    document.body.append(dlg);
    dlg.showModal();
  });
}

export function promptDialog({ title, label, value = "", confirmText = "Save", extra }) {
  return dialogBase((close) => {
    const input = h("input", { class: "input", type: "text", value, maxlength: 60, "aria-label": label, autocomplete: "off" });
    const form = h("form", { onsubmit: (e) => { e.preventDefault(); close(input.value.trim() || null); } },
      h("h2", null, title), h("label", { class: "field" }, h("span", { class: "small" }, label), input), extra || null,
      h("div", { class: "actions" },
        h("button", { class: "btn", type: "button", onclick: () => close(null) }, "Cancel"),
        h("button", { class: "btn primary", type: "submit" }, confirmText)));
    setTimeout(() => { input.focus(); input.select(); }, 30);
    return form;
  });
}

export function confirmDialog({ title, body, confirmText = "OK", cancelText = "Cancel" }) {
  return dialogBase((close) => {
    const form = h("form", { onsubmit: (e) => { e.preventDefault(); close(true); } },
      h("h2", null, title), h("p", { class: "muted" }, body),
      h("div", { class: "actions" },
        h("button", { class: "btn", type: "button", onclick: () => close(false) }, cancelText),
        h("button", { class: "btn primary", type: "submit" }, confirmText)));
    return form;
  }).then((v) => !!v);
}

/** Custom dialog with arbitrary content. build(close) returns the form element. */
export function customDialog(build) { return dialogBase(build); }

export const fmtPct = (v) => `${Math.round(v * 100)}%`;
export const fmtSecs = (s) => (s <= 0 ? "Instant" : `${s.toFixed(s < 10 ? 1 : 0)} s`);
