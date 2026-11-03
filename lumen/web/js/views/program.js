// Program: select lights, set values in the Programmer. The sheet shows what each light is doing and why.
import iro from "../../vendor/iro.js";
import { cmd, cmdThrottled } from "../api.js";
import { h, slider, segmented, keycap, prettyKey, icon, failure, field, pct } from "../ui.js";
import { S, L, keysFor, colourCss, rgbToHex, hexToRgb, findButton } from "../data.js";
import { stage } from "../lens.js";
import { recordSheet, saveGroupSheet } from "../sheets.js";

export function mount(root, ctx) {
  const st = stage({ numbered: true, tall: true });
  const rows = new Map();
  const tbody = h("tbody", null, S().rig.units.map((u) => {
    const cells = ["num", "name", "addr", "int", "col", "fx", "src"].map(() => h("td"));
    cells[0].className = "num"; cells[2].className = "num addr"; cells[3].className = "num";
    const tr = h("tr", { class: "rowbtn", onclick: () => cmd("select", { pars: u.pars }).catch(failure) }, cells);
    cells[0].textContent = u.id === u.pars[0] && u.pars.length === 1 ? u.name : u.name;
    cells[1].textContent = u.pars.length > 1 ? `${u.pars.length} pars` : "";
    cells[2].textContent = u.address;
    rows.set(u.id, { tr, cells, u });
    return tr;
  }));
  const sheet = h("div", { style: { margin: "0 12px 12px", overflow: "auto", maxHeight: "300px", border: "1px solid var(--sep)", borderRadius: "var(--r-panel)" } },
    h("table", { class: "tbl", "aria-label": "Fixture sheet" }, h("thead", null, h("tr", null, ["Light", "Pars", "Addr", "Int", "Colour", "Effect", "Source"].map((t, i) => h("th", { class: i === 2 || i === 3 ? "num" : "" }, t)))), tbody));

  // inspector
  let picker = null, quiet = false;
  const wheelBox = h("div", { class: "wheel-box" });
  picker = new iro.ColorPicker(wheelBox, { width: 220, color: "#ff9a4d", layout: [{ component: iro.ui.Wheel }, { component: iro.ui.Slider, options: { sliderType: "value" } }] });
  const hsv = { h: h("input", { class: "input num", type: "number", min: 0, max: 360, "aria-label": "Hue" }), s: h("input", { class: "input num", type: "number", min: 0, max: 100, "aria-label": "Saturation" }) };
  const send = (c) => { if (quiet) return; cmdThrottled("pc", "prog.colour", { hex: c.hexString.toLowerCase(), white: 0 }); };
  picker.on("input:change", (c) => { hsv.h.value = Math.round(c.hsv.h); hsv.s.value = Math.round(c.hsv.s); send(c); });
  hsv.h.onchange = hsv.s.onchange = () => { picker.color.hsv = { h: Number(hsv.h.value), s: Number(hsv.s.value), v: picker.color.hsv.v }; send(picker.color); };
  const chan = {};
  const rgbw = ["red", "green", "blue", "white"].map((a, i) => {
    const sl = slider({ label: `${["Red", "Green", "Blue", "White"][i]} 0 to 255`, min: 0, max: 255, value: 0, onInput: (v) => cmdThrottled("pa" + a, "prog.attr", { attr: a, value: v / 255 }) });
    chan[a] = sl;
    return h("div", { class: "row" }, h("span", { class: "mono", style: { width: "14px" } }, "RGBW"[i]), h("div", { class: "grow" }, sl.el));
  });
  const noWhite = h("p", { class: "small", hidden: true }, "No white channel on side pars. White is mixed into red, green and blue there.");
  const fromC = h("input", { type: "color", value: "#ff9a3c", "aria-label": "Fan from colour", style: { width: "40px", height: "28px" } });
  const toC = h("input", { type: "color", value: "#ff2d6a", "aria-label": "Fan to colour", style: { width: "40px", height: "28px" } });
  const fan = h("button", { type: "button", class: "btn", onclick: () => cmd("prog.fan", { from: { hex: fromC.value }, to: { hex: toC.value } }).catch(failure) }, "Fan across selection");
  const inten = slider({ label: "Intensity", min: 0, max: 100, value: 0, fmt: (v) => v + "%", onInput: (v) => cmdThrottled("pi", "prog.intensity", { value: v / 100 }) });
  const intChips = h("div", { class: "btn-row" }, S().palettes.intensity.map((p) => h("button", { type: "button", class: "btn", onclick: () => cmd("prog.intensity", { value: p.value, palette: p.id }).catch(failure) }, p.name)));
  const pf = segmented({ label: "Programmer fade", value: "0", options: [["0", "Instant"], ["0.5", "0.5 s"], ["1", "1 s"], ["2", "2 s"]].map(([v, l]) => ({ value: v, label: l })), onSelect: (v) => cmd("transition", { programmer_fade: Number(v) }).catch(failure) });
  const none = h("p", { class: "muted" }, "Click a light or a group to start. Everything you change here goes on top of the show until you clear it.");
  const body = h("div", { class: "stack" },
    h("div", { class: "row" }, h("label", { class: "row" }, "H", hsv.h), h("label", { class: "row" }, "S", hsv.s)),
    wheelBox, h("div", { class: "rgbw" }, rgbw), noWhite,
    h("div", { class: "row wrap" }, fromC, toC, fan),
    h("div", { class: "field" }, h("span", { class: "flabel" }, "Intensity"), inten.el, intChips),
    h("div", { class: "field" }, h("span", { class: "flabel" }, "Programmer fade"), pf),
    h("div", { class: "btn-row" },
      h("button", { type: "button", class: "btn", onclick: () => cmd("prog.clear").catch(failure) }, "Clear", keycap(prettyKey(keysFor("clear")[0]))),
      h("button", { type: "button", class: "btn go", onclick: () => recordSheet(ctx.page) }, icon("record"), "Record", keycap(prettyKey(keysFor("record")[0]))),
      h("button", { type: "button", class: "btn", onclick: () => saveGroupSheet() }, "Save group", keycap(prettyKey(keysFor("save_group")[0])))));
  const head = h("h3", null, "Inspector");
  root.append(h("div", { class: "cols" },
    h("div", null, st.el, sheet),
    h("aside", { class: "insp" }, head, none, body)));

  const srcName = (id) => (id === "programmer" ? "Programmer" : id === "follow" ? "Follow screen" : id && id.startsWith("cl:") ? (S().cuelists.find((c) => c.id === id.slice(3)) || {}).name : (findButton(id) || { b: { name: id } }).b.name);
  function update(live) {
    st.update(live);
    const sel = live.selection;
    none.hidden = sel.length > 0; body.hidden = sel.length === 0;
    head.textContent = sel.length ? `${sel.length} ${sel.length === 1 ? "light" : "lights"} selected` : "Inspector";
    if (sel.length) {
      const v = live.vals[sel[0]];
      quiet = true;
      if (!root.contains(document.activeElement) || document.activeElement.tagName === "BODY") {
        picker.color.hexString = rgbToHex(v[1], v[2], v[3]);
        hsv.h.value = Math.round(picker.color.hsv.h); hsv.s.value = Math.round(picker.color.hsv.s);
      }
      quiet = false;
      ["red", "green", "blue", "white"].forEach((a, i) => chan[a].set(Math.round(v[i + 1] * 255)));
      inten.set(Math.round(v[0] * 100));
      noWhite.hidden = !sel.some((p) => !S().rig.pars.find((x) => x.id === p).has_white);
      pf.set(String(live.tr.programmer_fade));
    }
    const selSet = new Set(sel);
    for (const { tr, cells, u } of rows.values()) {
      const par = u.pars[0], val = live.vals[par], src = live.src[par] || {};
      tr.classList.toggle("sel", u.pars.some((p) => selSet.has(p)));
      cells[3].textContent = Math.round(val[0] * 100) + "%";
      cells[4].replaceChildren(h("span", { class: "lens", style: { display: "inline-block", width: "12px", height: "12px", verticalAlign: "middle", marginRight: "6px", background: colourCss(rgbToHex(val[1], val[2], val[3]), val[4]) } }), rgbToHex(val[1], val[2], val[3]));
      const fxNames = live.fx.filter((f) => f.targets.some((p) => u.pars.includes(p))).map((f) => f.name);
      cells[5].textContent = fxNames.join(", ");
      const mine = src.colour === "programmer" || src.intensity === "programmer";
      cells[6].textContent = srcName(src.colour || src.intensity) || "Home";
      cells[6].className = mine ? "accent-t" : "";
    }
  }
  return { update };
}
