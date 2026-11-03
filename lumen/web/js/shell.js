// The frame every screen shares: toolbar, Groups sidebar and the executor bar.
import { cmd, cmdThrottled, setToken } from "./api.js";
import { h, icon, keycap, prettyKey, segmented, slider, popover, toast, failure, isMac } from "./ui.js";
import { S, L, keysFor, mainCuelist, allButtons, findButton, ownedOf, isOperator } from "./data.js";
import { lensStrip } from "./lens.js";
import { curveEditor } from "./curve.js";
import { unlockSheet, saveGroupSheet, shortcutsOverlay, withStrobe } from "./sheets.js";

export const WORKSPACES = [["quick", "Quick"], ["live", "Live"], ["program", "Program"], ["effects", "Effects"], ["cues", "Cues"], ["faders", "Faders"], ["follow", "Follow"], ["setup", "Setup"]];
export const VOLUNTEER_WS = [["quick", "Quick"], ["run", "Run sheet"]];
const kc = (action) => { const k = keysFor(action)[0]; return k ? keycap(prettyKey(k)) : null; };

// ----- toolbar ------------------------------------------------------------------------------------

export function buildToolbar(root, route, go) {
  const operator = isOperator();
  root.replaceChildren();
  const ws = segmented({ label: "Workspace", size: "ws", value: route, options: (operator ? WORKSPACES : VOLUNTEER_WS).map(([v, l], i) => ({ value: v, label: l, title: operator ? `${l} (${isMac ? "⌘" : "Ctrl"}${i + 1})` : l })), onSelect: go });
  const showBtn = h("button", { type: "button", class: "btn quiet", "aria-haspopup": "dialog", onclick: () => showMenu(showBtn) }, mainCuelist().name);
  const left = h("div", { class: "brand" }, icon("lens", 18), "Lumen", operator ? showBtn : null);

  const pill = h("span", { class: "pill", id: "pill" }, h("i"), h("span", null, "Connecting"));
  const lockBtn = lockButton(operator);
  const right = h("div", { class: "tb-right" });
  const u = { beats: null, tempoNum: null, blind: null, freeze: null };
  if (operator) {
    const beats = h("span", { class: "beats", "aria-hidden": "true" }, [0, 1, 2, 3].map(() => h("i")));
    const num = h("button", { type: "button", class: "btn quiet", title: "Set the tempo", onclick: (e) => bpmPopover(e.currentTarget) }, "-- BPM");
    const tap = h("button", { type: "button", class: "btn", onclick: () => cmd("tempo.tap").catch(failure) }, icon("tap"), "Tap", kc("tap"));
    const blind = h("button", { type: "button", class: "btn", "aria-pressed": "false", title: "Edits do not reach the lights", onclick: () => cmd("blind").catch(failure) }, "Blind", kc("blind"));
    const freeze = h("button", { type: "button", class: "btn", "aria-pressed": "false", title: "Hold the lights exactly as they are", onclick: () => cmd("freeze").catch(failure) }, "Freeze", kc("freeze"));
    right.append(h("div", { class: "tempo" }, num, beats, tap), blind, freeze);
    Object.assign(u, { beats, tempoNum: num, blind, freeze });
  }
  right.append(pill, lockBtn, h("button", { type: "button", class: "btn quiet", "aria-label": "Keyboard shortcuts", title: "Keyboard shortcuts (?)", onclick: () => shortcutsOverlay() }, icon("help")));
  root.append(left, h("div", { class: "tb-mid" }, ws), right);
  return (live) => {
    if (!live) return;
    const o = live.output;
    const bad = !o.connected;
    pill.className = "pill" + (o.mode === "sim" ? " practice" : bad ? " bad" : "");
    pill.lastChild.textContent = o.mode === "sim" ? "Practice · lights not changing" : bad ? "Adapter not responding" : "Live · USB adapter";
    if (u.beats) {
      [...u.beats.children].forEach((d, i) => d.classList.toggle("on", Math.floor(live.beat) % 4 === i));
      u.tempoNum.textContent = `${live.bpm} BPM`;
      u.blind.setAttribute("aria-pressed", live.blind);
      u.freeze.setAttribute("aria-pressed", live.freeze);
    }
  };
}

function lockButton(operator) {
  let timer = null, start = 0;
  const label = h("span", null, operator ? "Operator" : "Volunteer · hold 2 s to unlock");
  const prog = h("span", { class: "small mono", "aria-hidden": "true" });
  const b = h("button", { type: "button", class: "pill mode-pill", "aria-label": operator ? "Operator mode. Click to lock to Volunteer." : "Volunteer mode. Hold for 2 seconds to unlock, or press Enter to enter a PIN." }, icon(operator ? "unlock" : "lock"), label, prog);
  if (operator) { b.addEventListener("click", lock); return b; }
  const cancel = () => { clearInterval(timer); timer = null; prog.textContent = ""; };
  b.addEventListener("pointerdown", () => {
    start = performance.now();
    timer = setInterval(async () => {
      const t = (performance.now() - start) / 2000;
      prog.textContent = Math.round(Math.min(t, 1) * 100) + "%";
      if (t >= 1) { cancel(); try { const r = await cmd("mode.unlock", { hold: true }); setToken(r.token); } catch (e) { failure(e); } }
    }, 50);
  });
  for (const ev of ["pointerup", "pointerleave", "pointercancel"]) b.addEventListener(ev, cancel);
  b.addEventListener("click", (e) => { if (e.detail === 0 || performance.now() - start < 400) unlockSheet(); });
  return b;
}
export async function lock() { try { await cmd("mode.lock"); setToken(null); } catch (e) { failure(e); } }

function showMenu(anchor) {
  const body = h("div", { class: "stack" },
    h("button", { type: "button", class: "btn", onclick: () => { cmd("show.save").then(() => toast("Show saved.")).catch(failure); } }, "Save show", kc("save")),
    h("div", { class: "field" }, h("span", { class: "flabel" }, "Theme"), segmented({ label: "Theme", value: document.documentElement.dataset.theme, options: [{ value: "dark", label: "Dark" }, { value: "light", label: "Light" }], onSelect: (v) => setTheme(v) })));
  popover(anchor, body);
}
export function setTheme(v) {
  document.documentElement.dataset.theme = v;
  try { localStorage.setItem("lumen.theme", v); } catch { /* storage blocked */ }
}

function bpmPopover(anchor) {
  const input = h("input", { class: "input num", type: "number", min: 30, max: 240, value: Math.round(L().bpm), "aria-label": "Beats per minute", onchange: () => cmd("tempo.set", { bpm: Number(input.value) }).catch(failure) });
  const scale = segmented({ label: "Tempo scale", value: String(L().tempo_scale), options: [{ value: "0.5", label: "Half" }, { value: "1", label: "Normal" }, { value: "2", label: "Double" }], onSelect: (v) => cmd("tempo.scale", { value: Number(v) }).catch(failure) });
  popover(anchor, h("div", { class: "stack" }, h("label", { class: "field" }, h("span", { class: "flabel" }, "BPM"), input), scale,
    h("button", { type: "button", class: "btn", onclick: () => cmd("tempo.resync").catch(failure) }, "Re-sync downbeat", kc("resync"))));
}

// ----- groups sidebar ---------------------------------------------------------------------------------

export function buildGroups(root) {
  root.replaceChildren();
  const rows = [];
  root.append(h("h2", null, "Groups"));
  S().groups.forEach((g, i) => {
    const owned = new Map(g.pars.map((p) => [p, "#8e8e93"]));
    const b = h("button", { type: "button", class: "grow-btn", "aria-pressed": "false", title: `Select ${g.name}. Press G then ${i + 1}.`,
      onclick: (e) => cmd("select.group", { id: g.id, mode: e.metaKey || e.ctrlKey ? "toggle" : e.shiftKey ? "add" : "set" }).catch(failure) },
      h("span", { class: "n" }, i + 1), h("span", null, g.name), lensStrip(owned), h("span", { class: "c" }, g.pars.length));
    rows.push([b, g]);
    root.append(b);
  });
  root.append(h("div", { class: "panel" }, h("button", { type: "button", class: "btn", onclick: () => saveGroupSheet() }, icon("plus"), "Save group", kc("save_group"))));
  return (live) => {
    const sel = new Set((live && live.selection) || []);
    for (const [b, g] of rows) b.setAttribute("aria-pressed", String(sel.size === g.pars.length && g.pars.every((p) => sel.has(p))));
  };
}

// ----- executor bar -------------------------------------------------------------------------------------

export function buildExecBar(root) {
  root.replaceChildren();
  const cl = mainCuelist();
  const now = h("div", null), next = h("div", { class: "small" });
  const go = h("button", { type: "button", class: "gobtn", "aria-label": "GO, next cue", onclick: () => cmd("cue.go").catch(failure) }, "GO", h("span", { style: { marginLeft: "6px" } }, kc("go")));
  const back = h("button", { type: "button", class: "btn", onclick: () => cmd("cue.back").catch(failure) }, "Back", kc("back"));
  const prog = h("div", { style: { height: "2px", background: "var(--t1)", width: "0%" } });
  root.append(h("div", { class: "main-ex" }, h("div", { class: "names" }, h("strong", null, cl.name), now, next, h("div", { style: { background: "var(--s3)", height: "2px" } }, prog)),
    h("div", { class: "stack", style: { gap: "4px" } }, go, back)));

  const exs = S().executors.map((ex, i) => {
    const def = ex.pb ? (ex.pb.startsWith("cl:") ? { name: S().cuelists.find((c) => c.id === ex.pb.slice(3))?.name || "Cuelist", items: [], effects: [] } : findButton(ex.pb)?.b) : null;
    const nm = h("button", { type: "button", class: "nm", title: def ? `${def.name}. Click to toggle, right-click to reassign.` : "Empty. Assign something to this executor.",
      onclick: (e) => (def ? toggleExec(i) : assignPopover(e.currentTarget, i)), oncontextmenu: (e) => { e.preventDefault(); assignPopover(e.currentTarget, i); } }, def ? def.name : "Empty");
    const sl = slider({ label: `Executor ${i + 1} level`, min: 0, max: 100, value: 100, onInput: (v) => ex.pb && cmdThrottled("ex" + i, "exec.level", { slot: i, value: v / 100 }) });
    const pc = h("span", { class: "pc" }, "100%");
    const fx = h("div", { class: "ex" }, nm, h("div", { class: "fl" }, def ? lensStrip(ownedOf(def)) : h("span"), kc(`exec${i + 1}`)), h("div", { class: "fl" }, sl.el, pc));
    sl.input.disabled = !ex.pb;
    if (!ex.pb) fx.append(h("button", { type: "button", class: "btn quiet", style: { height: "22px", padding: "0 4px", fontSize: "11px" }, onclick: (e) => assignPopover(e.currentTarget, i) }, "Assign"));
    root.append(fx);
    return { fx, sl, pc, pb: ex.pb };
  });

  const chips = segmented({ label: "Transition time", value: "2", options: [{ value: "0", label: "Snap" }, ...[0.5, 1, 2, 5].map((v) => ({ value: String(v), label: String(v) }))], onSelect: (v) => cmd("transition", { transition: Number(v) }).catch(failure) });
  const custom = h("input", { class: "input num", type: "number", min: 0, max: S().max_transition, step: 0.5, "aria-label": "Custom transition seconds", onchange: () => cmd("transition", { transition: Number(custom.value) }).catch(failure) });
  const curveBtn = h("button", { type: "button", class: "btn", "aria-haspopup": "dialog", onclick: () => curvePopover(curveBtn) }, icon("curve"), "Curve");
  root.append(h("div", { class: "tr-block" }, h("span", { class: "small" }, "Transition (s) ", kc("trans_down"), kc("trans_up")), chips, h("div", { class: "row" }, custom, curveBtn)));

  const gm = slider({ label: "Grand master", min: 0, max: 100, value: 100, fmt: (v) => v + "%", onInput: (v) => cmdThrottled("gm", "master", { value: v / 100 }) });
  const gmLabel = h("span", { class: "small" }, "Master");
  const bo = h("button", { type: "button", class: "btn danger blackout", "aria-pressed": "false", onclick: () => cmd("blackout").catch(failure) }, h("span", null, "Blackout"), kc("blackout"));
  root.append(h("div", { class: "pushr" }, h("div", { class: "gm-block" }, h("div", { class: "row spread" }, gmLabel, h("span", null, kc("master_up"), kc("master_down"))), gm.el), bo));

  return (live) => {
    if (!live) return;
    const c = live.cuelists[cl.id], cues = cl.cues;
    now.textContent = c && c.index >= 0 && cues[c.index] ? `Now: ${cues[c.index].number} ${cues[c.index].name}` : "Now: nothing yet";
    const nx = cues[(c ? c.index : -1) + 1];
    next.textContent = nx ? `Next: ${nx.number} ${nx.name}` : "End of list";
    prog.style.width = c && c.index >= 0 ? Math.round(c.progress * 100) + "%" : "0%";
    go.disabled = !nx;
    exs.forEach((e) => {
      if (!e.pb) return;
      const st = e.pb.startsWith("cl:") ? live.cuelists[e.pb.slice(3)] : live.pbs[e.pb];
      const active = e.pb.startsWith("cl:") ? !!(st && st.active) : !!(st && !st.off);
      e.fx.classList.toggle("active", active);
      const lvl = st ? st.level : 1;
      e.sl.set(Math.round(lvl * 100));
      e.pc.textContent = Math.round(lvl * 100) + "%";
    });
    const t = String(live.tr.transition);
    chips.set(["0", "0.5", "1", "2", "5"].includes(t) ? t : "");
    if (document.activeElement !== custom) custom.value = live.tr.transition;
    gm.set(Math.round(live.master * 100));
    gmLabel.textContent = `Master ${Math.round(live.master * 100)}%`;
    bo.classList.toggle("fill", live.blackout);
    bo.setAttribute("aria-pressed", live.blackout);
    bo.firstChild.textContent = live.blackout ? "Blackout on" : "Blackout";
  };
}

function toggleExec(i) {
  cmd("exec.press", { slot: i }).catch((e) => { if (/strobe/i.test(e.message)) return withStrobe("exec.press", { slot: i }, true).catch(failure); failure(e); });
}

function assignPopover(anchor, i) {
  const opts = [{ id: "", name: "Empty" }, ...S().cuelists.map((c) => ({ id: "cl:" + c.id, name: `${c.name} (cuelist)` })), ...allButtons().map(({ b }) => ({ id: b.id, name: b.name }))];
  const list = h("div", { class: "stack", style: { maxHeight: "320px", overflow: "auto", gap: "2px" } }, opts.map((o) => h("button", { type: "button", class: "btn quiet", style: { justifyContent: "flex-start" }, onclick: () => { p.close(); cmd("exec.assign", { slot: i, pb: o.id }).catch(failure); } }, o.name)));
  const p = popover(anchor, list, { placement: "top-start" });
}

function curvePopover(anchor) {
  const ed = curveEditor({ value: L().tr.curve, onChange: (c) => cmd("transition", { curve: c }).catch(failure) });
  popover(anchor, h("div", { class: "stack" }, h("strong", null, "Fade curve"), ed.el), { placement: "top-start" });
}
