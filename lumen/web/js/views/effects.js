// Effects: pick a template, shape it, see the phase of every light, then run it, save it or record it.
import { cmd } from "../api.js";
import { h, slider, segmented, keycap, prettyKey, icon, failure, popover, toast, sheet } from "../ui.js";
import { S, L, keysFor, colourOf, colourCss, groupLabel, allButtons, mainCuelist } from "../data.js";
import { stage } from "../lens.js";
import { withStrobe, recordSheet } from "../sheets.js";

const clone = (v) => JSON.parse(JSON.stringify(v));
let saved = null;

export function mount(root, ctx) {
  const T = S().templates;
  // The effect being edited. where says which stored effect changes follow: nothing yet, the Programmer, a button, a cue or a Motion palette.
  let fx = saved || { template: "colour_chase", params: clone(T.colour_chase.defaults), targets: [], name: "", where: null };
  saved = fx;
  let timer = null;

  const st = stage({ numbered: false });
  const lib = h("aside", null);
  const insp = h("aside", { class: "insp" });
  const tlHost = h("div", { class: "timeline", "aria-label": "Phase timeline" });
  const playhead = h("div", { class: "playhead", "aria-hidden": "true" });
  const running = h("div", { class: "panel" });
  const caption = h("p", { class: "small" });

  function libraryDraw() {
    lib.replaceChildren();
    for (const kind of ["colour", "intensity", "strobe"]) {
      lib.append(h("h3", { class: "sect-title", style: { padding: "12px 12px 0" } }, { colour: "Colour", intensity: "Intensity", strobe: "Strobe" }[kind]));
      for (const [id, t] of Object.entries(T).filter(([, t]) => t.kind === kind)) {
        lib.append(h("button", { type: "button", class: "lib-row", "aria-pressed": String(fx.template === id), onclick: () => choose(id) }, icon(t.glyph), t.label));
      }
    }
    if (T.strobe) lib.append(h("p", { class: "small", style: { padding: "4px 12px" } }, "10 Hz max. Asks first."));
    lib.append(running);
  }
  function choose(id) {
    const keepTargets = fx.targets;
    fx = saved = { template: id, params: clone(T[id].defaults), targets: keepTargets, name: "", where: null };
    redraw();
  }
  function useSelection() {
    const sel = L().selection;
    if (!sel.length) return toast("Select lights first. Click them on the stage or pick a group.", "error");
    fx.targets = sel.slice();
    changed();
    redraw();
  }

  function colourList() {
    const wrap = h("div", { class: "row wrap" });
    fx.params.colours.forEach((c, i) => {
      const cc = colourOf(c);
      wrap.append(h("button", { type: "button", class: "sw-btn", style: { background: cc ? colourCss(cc.hex, cc.white) : "var(--s3)", width: "32px", height: "32px" }, title: (cc && cc.name) || (cc && cc.hex) || "Colour",
        "aria-label": `Colour ${i + 1}: ${(cc && (cc.name || cc.hex)) || "missing"}. Click to change.`, onclick: (e) => pickColour(e.currentTarget, i) }));
    });
    if (fx.params.colours.length < 8) wrap.append(h("button", { type: "button", class: "btn", "aria-label": "Add a colour", onclick: (e) => pickColour(e.currentTarget, -1) }, icon("plus")));
    return wrap;
  }
  function pickColour(anchor, i) {
    const list = h("div", { class: "chips", style: { gridTemplateColumns: "repeat(5, 40px)", padding: 0 } }, S().palettes.colour.map((p) => h("button", { type: "button", class: "sw-btn", title: p.name, "aria-label": p.name, style: { background: colourCss(p.hex, p.white), width: "36px", height: "36px", borderRadius: "6px" },
      onclick: () => { pop.close(); if (i < 0) fx.params.colours.push({ palette: p.id }); else fx.params.colours[i] = { palette: p.id }; changed(); redraw(); } })));
    const rm = i >= 0 && fx.params.colours.length > 2 ? h("button", { type: "button", class: "btn", onclick: () => { pop.close(); fx.params.colours.splice(i, 1); changed(); redraw(); } }, icon("trash"), "Remove") : null;
    const pop = popover(anchor, h("div", { class: "stack" }, list, rm));
  }

  const num = (label, key, min, max, step, fmt, extra) => {
    const sl = slider({ label, min, max, step, value: fx.params[key], fmt, onInput: (v) => { fx.params[key] = v; changed(); extra && extra(v); } });
    return h("div", { class: "field" }, h("span", { class: "flabel" }, label), sl.el);
  };

  function inspDraw() {
    const p = fx.params, kind = T[fx.template].kind;
    insp.replaceChildren();
    insp.append(h("div", { class: "field" }, h("span", { class: "flabel" }, "Targets"), h("div", { class: "row spread" }, h("strong", null, fx.targets.length ? groupLabel(fx.targets) : "No lights yet"), h("button", { type: "button", class: "btn", onclick: useSelection }, "Use selection"))));
    const rate = segmented({ label: "Rate", value: p.rate.mode, options: [{ value: "free", label: "Free" }, { value: "tempo", label: "Tempo" }], onSelect: (v) => { p.rate.mode = v; changed(); redraw(); } });
    const rateBody = p.rate.mode === "free"
      ? slider({ label: "Seconds per cycle", min: 0.1, max: 30, step: 0.1, value: p.rate.seconds, fmt: (v) => v.toFixed(1) + " s per cycle", onInput: (v) => { p.rate.seconds = v; changed(); } }).el : null;
    const beats = p.rate.mode === "tempo" ? h("div", { class: "row wrap" }, h("span", { class: "small" }, "1 cycle every"), S().beat_choices.map((b) => h("button", { type: "button", class: "btn", "aria-pressed": String(p.rate.beats === b), onclick: () => { p.rate.beats = b; changed(); redraw(); } }, { 0.25: "¼", 0.5: "½" }[b] || String(b))), h("span", { class: "small" }, "beats")) : null;
    insp.append(h("div", { class: "field" }, h("span", { class: "flabel" }, "Rate"), rate, rateBody, beats));
    if (kind !== "strobe") insp.append(num("Size", "size", 0, 100, 1, (v) => v + "%"));
    const per = h("span", { class: "small" });
    const setCap = () => (per.textContent = `Each light ${Math.round(p.spread / Math.max(1, new Set(fx.targets.map((t) => S().rig.units.find((u) => u.pars.includes(t))?.id)).size))}° behind the last`);
    insp.append(num("Spread", "spread", 0, 360, 1, (v) => v + "°", setCap), per);
    setCap();
    const order = segmented({ label: "Order", value: p.order, options: [["ltr", "Left to right"], ["rtl", "Right to left"], ["centre_out", "Centre out"], ["outside_in", "Outside in"], ["random", "Random"]].map(([v, l]) => ({ value: v, label: l })), onSelect: (v) => { p.order = v; changed(); } });
    insp.append(h("div", { class: "field" }, h("span", { class: "flabel" }, "Order"), order, h("button", { type: "button", class: "btn", style: { justifySelf: "start" }, onclick: () => { p.order = "random"; p.seed = Math.floor(Math.random() * 99999); changed(); redraw(); } }, "Shuffle")));
    insp.append(h("div", { class: "row wrap" },
      h("div", { class: "field" }, h("span", { class: "flabel" }, "Wings"), segmented({ label: "Wings", value: String(p.wings), options: [{ value: "0", label: "Off" }, { value: "2", label: "2" }, { value: "3", label: "3" }], onSelect: (v) => { p.wings = Number(v); changed(); } })),
      h("div", { class: "field" }, h("span", { class: "flabel" }, "Blocks"), segmented({ label: "Blocks", value: String(p.blocks), options: [1, 2, 3, 4, 5, 6].map((b) => ({ value: String(b), label: String(b) })), onSelect: (v) => { p.blocks = Number(v); changed(); } }))));
    if (kind === "colour" && fx.template !== "rainbow") insp.append(h("div", { class: "field" }, h("span", { class: "flabel" }, "Colours (2 to 8)"), colourList()));
    if (kind !== "strobe") insp.append(num("Smoothness", "smoothness", 0, 100, 1, (v) => v + "%"), h("span", { class: "small" }, "0 cuts, 100 blends fully"));
    insp.append(h("div", { class: "field" }, h("span", { class: "flabel" }, "Direction"), segmented({ label: "Direction", value: p.direction, options: [["forward", "Forward"], ["back", "Back"], ["bounce", "Bounce"]].map(([v, l]) => ({ value: v, label: l })), onSelect: (v) => { p.direction = v; changed(); } })));
    insp.append(h("div", { class: "row" }, num("Effect fade in", "fade_in", 0, 20, 0.5, (v) => v + " s"), num("Effect fade out", "fade_out", 0, 20, 0.5, (v) => v + " s")));
    insp.append(h("div", { class: "field" }, h("span", { class: "flabel" }, "Speed group"), segmented({ label: "Speed group", value: p.speed_group || "none", options: [["none", "None"], ["A", "A"], ["B", "B"]].map(([v, l]) => ({ value: v, label: l })), onSelect: (v) => { p.speed_group = v === "none" ? null : v; changed(); } })));
    if (kind === "intensity") insp.append(h("p", { class: "small" }, "An intensity effect multiplies the brightness underneath. It never sets brightness itself."));
    const stop = h("button", { type: "button", class: "btn", disabled: !fx.where, onclick: stopFx }, "Stop effect");
    insp.append(h("div", { class: "btn-row" },
      h("button", { type: "button", class: "btn go", onclick: start }, fx.where ? "Restart" : "Start effect"),
      h("button", { type: "button", class: "btn", onclick: saveMotion }, "Save as Motion palette"),
      h("button", { type: "button", class: "btn", disabled: !fx.where || fx.where.type !== "programmer", onclick: () => recordSheet(ctx.page) }, icon("record"), "Record to Live", keycap(prettyKey(keysFor("record")[0]))),
      stop));
    if (fx.template === "strobe") insp.append(h("p", { class: "small" }, "Strobe flashes the dimmer, 10 Hz at most. It cannot be recorded into a cue."));
  }

  async function start() {
    if (!fx.targets.length) return failure(new Error("Pick the lights first: select them, then press Use selection."));
    try {
      const args = { template: fx.template, params: fx.params, targets: fx.targets, name: T[fx.template].label };
      const r = await withStrobe("effect.start", args, fx.template === "strobe");
      if (r) { fx.where = { type: "programmer", id: r.id }; redraw(); }
    } catch (e) { failure(e); }
  }
  function stopFx() {
    if (!fx.where) return;
    const w = fx.where;
    const args = w.type === "programmer" ? { id: w.id } : { pb: w.pb, id: w.id };
    cmd("effect.stop", args).then(() => { fx.where = null; redraw(); }).catch(failure);
  }
  function saveMotion() {
    const name = h("input", { class: "input", type: "text", maxlength: 30, value: `${groupLabel(fx.targets.length ? fx.targets : ["c1"])} · ${T[fx.template].label}`, "aria-label": "Motion palette name", autofocus: true });
    sheet({ title: "Save as Motion palette", body: h("label", { class: "field" }, h("span", { class: "flabel" }, "Name"), name),
      actions: [{ label: "Cancel" }, { label: "Save", kind: "go", onClick: async () => { try { await cmd("effect.save_motion", { name: name.value, template: fx.template, params: fx.params, targets_group: S().groups.find((g) => fx.targets.length && g.pars.length === fx.targets.length && g.pars.every((p) => fx.targets.includes(p)))?.id }); toast("Saved to the Motion palettes."); } catch (e) { failure(e); return false; } } }] });
  }

  function changed() {
    clearTimeout(timer);
    timer = setTimeout(() => {
      if (fx.where) {
        const w = fx.where;
        const target = w.type === "programmer" ? { type: "programmer", id: w.id } : w.type === "live" ? { type: "live", pb: w.pb, id: w.id } : w.type === "cue" ? { type: "cue", cue: w.cue, id: w.id, cuelist: w.cuelist } : { type: "motion", id: w.id };
        cmd("effect.set", { target, template: fx.template, params: fx.params, targets: w.type === "motion" ? undefined : fx.targets }).catch(failure);
      }
      preview();
    }, 120);
  }
  async function preview() {
    const targets = fx.targets.length ? fx.targets : S().rig.pars.map((p) => p.id);
    try {
      const r = await cmd("effect.preview", { template: fx.template, params: fx.params, targets });
      drawTimeline(r.preview);
    } catch (e) { console.error("preview failed", e); }
  }
  function drawTimeline(pv) {
    tlHost.replaceChildren(h("div", { class: "row spread", style: { marginBottom: "6px" } }, h("strong", null, "One cycle"), h("span", { class: "small" }, pv.kind === "colour" ? "Colour over time, left to right" : "Brightness factor over time (white is full)")));
    for (const r of pv.rows) {
      const bands = h("div", { class: "bands" }, r.samples.map((s) => h("i", { style: { background: typeof s === "string" ? s : `rgba(245,245,247,${Math.max(0.05, s)})` } })));
      tlHost.append(h("div", { class: "tl-row" }, h("span", { class: "small mono" }, `${r.order} ${r.name}`), bands));
    }
    tlHost.append(playhead);
    caption.textContent = fx.targets.length ? "" : "Showing all lights. Select some and press Use selection to aim the effect.";
  }

  function runningDraw(live) {
    running.replaceChildren(h("h3", { class: "sect-title" }, "Running"));
    if (!live.fx.length) { running.append(h("p", { class: "small" }, "Nothing is running.")); return; }
    for (const f of live.fx) {
      running.append(h("button", { type: "button", class: "lib-row", style: { height: "auto", padding: "6px 12px" }, onclick: () => load(f, live) }, icon(T[f.template].glyph), h("span", null, `${f.name} (${f.kind})`, h("br"), h("span", { class: "small" }, groupLabel(f.targets)))));
    }
    const mine = live.fx.filter((f) => f.targets.some((t) => (live.selection || []).includes(t)));
    if (mine.length > 0) running.append(h("p", { class: "small", style: { marginTop: "6px" } }, `Running on the selection: ${mine.map((f) => f.name + " (" + f.kind + ")").join(" + ")}`));
  }
  function load(f, live) {
    let def = null, where = null;
    if (f.pb === "programmer") { def = live.prog_fx.find((d) => d.id === f.id); where = { type: "programmer", id: f.id }; }
    else if (f.pb.startsWith("cl:")) {
      for (const c of mainCuelist().cues) { const d = (c.effects || []).find((x) => x.id === f.id); if (d) { def = d; where = { type: "cue", cue: c.id, id: f.id, cuelist: mainCuelist().id }; } }
    } else { const b = allButtons().find((x) => x.b.id === f.pb); def = b && b.b.effects.find((x) => x.id === f.id); where = { type: "live", pb: f.pb, id: f.id }; }
    if (!def) return toast("That effect cannot be opened here.", "error");
    fx = saved = { template: def.template, params: clone(def.params), targets: def.targets.slice(), name: def.name, where };
    redraw();
  }

  function redraw() { libraryDraw(); inspDraw(); preview(); if (L()) runningDraw(L()); }
  root.append(h("div", { class: "cols left" }, lib, h("div", null, st.el, tlHost, h("div", { style: { padding: "0 12px" } }, caption)), insp));
  redraw();
  let sig = "";
  return {
    update(live) {
      st.update(live);
      const s = JSON.stringify(live.fx.map((f) => f.id + f.pb)) + live.selection.join();
      if (s !== sig) { sig = s; runningDraw(live); }
      const w = tlHost.clientWidth - 72;
      const p = fx.params;
      const cps = p.rate.mode === "tempo" ? (live.bpm * live.tempo_scale) / 60 / p.rate.beats : 1 / p.rate.seconds;
      playhead.style.left = 8 + 56 + ((performance.now() / 1000) * cps % 1) * Math.max(w, 0) + "px";
    },
  };
}
