import { store, cmd } from "../api.js";
import { h, segmented, failure, toast, promptDialog, confirmDialog } from "../ui.js";
import { kbd } from "../shortcuts.js";
import { fmtT } from "../fades.js";

const clone = (x) => JSON.parse(JSON.stringify(x));

export function mount(root) {
  let editing = false;
  let lastKey = "";

  const body = h("div", { class: "stack" });
  const setBody = (...els) => body.replaceChildren(...els.filter(Boolean));
  const mode = segmented({ label: "Run sheet mode", options: [{ value: false, label: "Run" }, { value: true, label: "Edit" }], value: false,
    onSelect: (v) => { editing = v; mode.set(v); lastKey = ""; render(); } });

  root.append(
    h("div", { class: "page-head" },
      h("div", null, h("h1", null, "Run sheet"), h("p", { class: "sub" }, "Your service in order. Press GO to move to the next step, or let a step carry on by itself.")), mode),
    body);

  const seqs = () => store.state.sequences;
  const current = () => seqs().find((s) => s.id === (store.live && store.live.seq.id)) || seqs()[0];
  const lookName = (id) => { const l = store.state.looks.find((x) => x.id === id); return l ? l.name : null; };

  function picker() {
    if (seqs().length < 2) return null;
    const sel = h("select", { class: "input", "aria-label": "Run sheet", onchange: () => cmd("seq.select", { id: sel.value }).catch(failure) },
      seqs().map((s) => h("option", { value: s.id, selected: s.id === current().id }, s.name)));
    return sel;
  }

  // ---------- run mode ----------
  let runRefs = null;
  function renderRun() {
    const seq = current();
    if (!seq || !seq.steps.length) {
      setBody(picker(), h("div", { class: "card empty" }, h("h3", null, "This run sheet has no steps yet"),
        h("p", null, "Switch to Edit to add the first step, like Walk-in or Worship."),
        h("button", { class: "btn primary", type: "button", onclick: () => { editing = true; mode.set(true); render(); } }, "Edit this run sheet")));
      runRefs = null;
      return;
    }
    const nowName = h("div", { class: "big" }, "");
    const nowSub = h("p", { class: "muted" }, "");
    const nextLine = h("p", { class: "muted" }, "");
    const countdown = h("p", { class: "small", hidden: true });
    const back = h("button", { class: "back", type: "button", onclick: () => cmd("seq.back", {}).catch(failure) }, h("span", { class: "lbl" }, "Back"), kbd("back"));
    const go = h("button", { class: "go", type: "button", onclick: () => cmd("seq.go", {}).catch(failure) }, h("span", { class: "lbl" }, "GO"), kbd("go"));
    const list = h("ol", { class: "steps" }, seq.steps.map((s, i) => {
      const li = h("li", { class: "step", "data-i": i },
        h("span", { class: "n" }, String(i + 1)),
        h("div", null, h("b", null, s.name), h("div", { class: "small" }, `${lookName(s.look_id) || "No look chosen"} · fade ${s.fade == null ? `${fmtT(store.live.fades.transition).toLowerCase()} (global)` : fmtT(s.fade).toLowerCase()} · ${s.follow ? `then continues after ${s.hold} s` : "waits for GO"}${s.effect ? ` · ${store.state.effect_types[s.effect].label}` : ""}`)),
        h("button", { class: "btn quiet", type: "button", "aria-label": `Jump to ${s.name}`, onclick: () => cmd("seq.jump", { index: i }).catch(failure) }, "Jump here"));
      return li;
    }));
    setBody(picker(),
      h("section", { class: "card nowline" }, nowName, nowSub, nextLine, countdown),
      h("div", { class: "gobar" }, back, go),
      h("section", { class: "card" }, h("h3", { style: { marginBottom: "6px" } }, seq.name), list),
      h("div", null, h("button", { class: "btn quiet", type: "button", onclick: () => cmd("seq.reset", {}).catch(failure) }, "Start over from the top")));
    runRefs = { seq, nowName, nowSub, nextLine, countdown, back, go, list };
    paintRun(store.live);
  }

  function paintRun(live) {
    if (!runRefs) return;
    const { seq, nowName, nowSub, nextLine, countdown, back, go, list } = runRefs;
    const i = live.seq.index, steps = seq.steps;
    nowName.textContent = i < 0 ? "Not started" : steps[i].name;
    nowSub.textContent = i < 0 ? "Press GO to start with the first step." : `${lookName(steps[i].look_id) || "No look"}${live.fading ? " (fading in)" : ""}`;
    nextLine.textContent = i + 1 < steps.length ? `Next: ${steps[i + 1].name}` : "That is the last step.";
    countdown.hidden = live.seq.countdown == null;
    if (live.seq.countdown != null) countdown.textContent = `Moving on by itself in ${Math.ceil(live.seq.countdown)} s.`;
    back.disabled = i <= 0;
    go.disabled = i + 1 >= steps.length;
    go.querySelector(".lbl").textContent = i + 1 >= steps.length && i >= 0 ? "Finished" : "GO";
    for (const li of list.children) {
      const n = Number(li.dataset.i);
      li.classList.toggle("current", n === i);
      li.classList.toggle("done", n < i);
      if (n === i) li.setAttribute("aria-current", "step"); else li.removeAttribute("aria-current");
    }
  }

  // ---------- edit mode ----------
  async function save(seq) { try { await cmd("seq.save", { sequence: seq }); } catch (e) { failure(e); } }

  function renderEdit() {
    const seq = clone(current());
    runRefs = null;
    const nameIn = h("input", { class: "input", type: "text", value: seq.name, maxlength: 60, "aria-label": "Run sheet name",
      onchange: () => { if (nameIn.value.trim()) { seq.name = nameIn.value.trim(); save(seq); } } });
    const lookOptions = (sel) => [h("option", { value: "", selected: !sel }, "Keep the lights as they are"),
      ...store.state.looks.map((l) => h("option", { value: l.id, selected: l.id === sel }, l.name)),
      sel && !lookName(sel) ? h("option", { value: sel, selected: true }, "(deleted look)") : null];
    const fxOptions = (sel) => [h("option", { value: "", selected: !sel }, "No effect"),
      ...Object.entries(store.state.effect_types).filter(([k]) => k !== "strobe").map(([k, t]) => h("option", { value: k, selected: k === sel }, t.label))];

    const fadeField = (st) => {
      const custom = st.fade != null;
      const input = h("input", { class: "input num", type: "number", min: 0, max: 60, step: 0.5, value: st.fade ?? store.live.fades.transition, "aria-label": `Fade seconds for ${st.name}`,
        onchange: (e) => { st.fade = Math.max(0, Math.min(60, Number(e.target.value) || 0)); save(seq); } });
      const seg = segmented({ label: `Fade for ${st.name}`, value: custom, options: [{ value: false, label: "Global" }, { value: true, label: "Custom" }],
        onSelect: (v) => { st.fade = v ? Number(input.value) || 0 : null; save(seq); } });
      return h("div", { class: "field" }, h("span", { class: "small" }, "Fade"), seg, custom ? h("span", { class: "row" }, input, h("span", { class: "small" }, "seconds")) : h("span", { class: "hint" }, `Uses the look's time, or the Transition (${fmtT(store.live.fades.transition)})`));
    };

    const rows = seq.steps.map((st, i) => {
      const num = (val, min, max, step, label, cb) => h("input", { class: "input num", type: "number", min, max, step, value: val, "aria-label": label, onchange: (e) => { cb(Math.max(min, Math.min(max, Number(e.target.value) || 0))); save(seq); } });
      const holdField = st.follow ? h("label", { class: "field" }, h("span", { class: "small" }, "Then wait (seconds)"), num(st.hold, 0, 3600, 1, `Seconds to wait after ${st.name}`, (v) => { st.hold = v; })) : null;
      const rule = segmented({ label: `After ${st.name}`, options: [{ value: false, label: "Wait for GO" }, { value: true, label: "Carry on" }], value: st.follow,
        onSelect: (v) => { st.follow = v; save(seq); } });
      return h("div", { class: "edit-step" },
        h("div", { class: "row" }, h("span", { class: "step" }, h("span", { class: "n" }, String(i + 1))),
          h("input", { class: "input grow", type: "text", value: st.name, maxlength: 60, "aria-label": `Name of step ${i + 1}`, onchange: (e) => { st.name = e.target.value.trim() || "Step"; save(seq); } }),
          h("button", { class: "btn quiet", type: "button", "aria-label": `Move ${st.name} up`, disabled: i === 0, onclick: () => { seq.steps.splice(i - 1, 0, seq.steps.splice(i, 1)[0]); save(seq); } }, "Up"),
          h("button", { class: "btn quiet", type: "button", "aria-label": `Move ${st.name} down`, disabled: i === seq.steps.length - 1, onclick: () => { seq.steps.splice(i + 1, 0, seq.steps.splice(i, 1)[0]); save(seq); } }, "Down"),
          h("button", { class: "btn quiet", type: "button", "aria-label": `Delete ${st.name}`, onclick: () => { seq.steps.splice(i, 1); save(seq); } }, "Delete")),
        h("div", { class: "edit-grid" },
          h("label", { class: "field" }, h("span", { class: "small" }, "Look"), h("select", { class: "input", onchange: (e) => { st.look_id = e.target.value || null; save(seq); } }, lookOptions(st.look_id))),
          fadeField(st, seq),
          h("label", { class: "field" }, h("span", { class: "small" }, "Effect"), h("select", { class: "input", onchange: (e) => { st.effect = e.target.value || null; save(seq); } }, fxOptions(st.effect))),
          h("div", { class: "field" }, h("span", { class: "small" }, "When it finishes"), rule), holdField));
    });

    const addStep = h("button", { class: "btn primary", type: "button", onclick: () => { seq.steps.push({ id: "", name: `Step ${seq.steps.length + 1}`, look_id: store.state.looks[0] ? store.state.looks[0].id : null, fade: null, follow: false, hold: 0, effect: null }); save(seq); } }, "Add a step");

    setBody(
      picker(),
      h("section", { class: "card stack" },
        h("label", { class: "field" }, h("span", { class: "small" }, "Run sheet name"), nameIn),
        h("div", { class: "row wrap" },
          h("button", { class: "btn", type: "button", onclick: async () => { const n = await promptDialog({ title: "New run sheet", label: "Name", confirmText: "Create" }); if (!n) return; try { const r = await cmd("seq.save", { sequence: { name: n, steps: [] } }); await cmd("seq.select", { id: r.new_id }); } catch (e) { failure(e); } } }, "New run sheet"),
          h("button", { class: "btn danger", type: "button", onclick: async () => { if (await confirmDialog({ title: `Delete “${seq.name}”?`, body: "The looks stay. Only this list of steps is removed.", confirmText: "Delete run sheet" })) cmd("seq.delete", { id: seq.id }).catch(failure); } }, "Delete this run sheet"))),
      h("section", { class: "card" }, seq.steps.length ? rows : h("div", { class: "empty" }, h("h3", null, "No steps yet"), h("p", null, "Add the first step, then choose its look and how long it fades.")), h("div", { style: { marginTop: "12px" } }, addStep)));
  }

  function render() {
    if (!store.state) return;
    if (editing) renderEdit(); else renderRun();
  }

  return {
    onState() { lastKey = ""; render(); },
    onLive(live) {
      const key = live.seq.id + "|" + (store.state ? store.state.rev : 0);
      if (key !== lastKey) { lastKey = key; if (live.seq.id !== (runRefs && runRefs.seq.id) || editing) render(); }
      paintRun(live);
    },
  };
}
