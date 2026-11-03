import { store, cmd, cmdThrottled } from "../api.js";
import { h, slider, switchEl, segmented, failure, toast, confirmDialog } from "../ui.js";
import { kbd } from "../shortcuts.js";

const GROUP_ORDER = ["sides", "center", "floor"];

const speedWord = (v) => (v < 0.25 ? "Very slow" : v < 0.5 ? "Slow" : v < 0.75 ? "Medium" : v < 0.9 ? "Fast" : "Very fast");
const pctWord = (v) => (v < 0.02 ? "None" : `${Math.round(v * 100)}%`);

export function mount(root) {
  const cardsEl = h("div", { class: "fx-types", role: "group", "aria-label": "Effects" });
  const panel = h("div", { class: "stack" });
  const stopBtn = h("button", { class: "btn", type: "button", hidden: true, onclick: () => cmd("effect.stop", {}).catch(failure) }, "Stop effect", kbd("stop_effect"));
  let builtFor = null;       // effect type the control panel was built for
  let ctl = null;            // { update(params, live) }

  async function start(type) {
    if (type === "strobe") {
      const ok = await confirmDialog({
        title: "Start the strobe?",
        body: "Flashing lights can trigger seizures in people with photosensitive epilepsy. Tell the room before you use it. Lumen never flashes faster than 10 times a second. Blackout or Stop effect ends it at any time.",
        confirmText: "Start strobe", cancelText: "Not now" });
      if (!ok) return;
      return cmd("effect.start", { type, params: {}, confirm_strobe: true }).catch(failure);
    }
    return cmd("effect.start", { type, params: {} }).catch(failure);
  }

  function buildCards(state, active) {
    cardsEl.replaceChildren(...Object.entries(state.effect_types).map(([type, t]) =>
      h("button", { class: "fx-card", type: "button", "aria-pressed": String(type === active), "data-type": type, onclick: () => start(type) },
        h("b", null, t.label), h("span", null, t.blurb))));
  }

  function buildPanel(state, type) {
    const t = state.effect_types[type];
    const set = (key, value) => cmdThrottled(`fx-${key}`, "effect.set", { type, params: { [key]: value } });
    const fields = {};
    const items = [];
    const mk = (key, title, fmt, extra) => {
      const val = h("span", { class: "val" }, "");
      const sl = slider({ label: title, value: 0, onInput: (v) => { val.textContent = fmt(v / 100); set(key, v / 100); } });
      fields[key] = { sl, val, fmt };
      return h("div", { class: "field" }, h("div", { class: "field-head" }, h("span", null, title), val), sl.el, extra || null);
    };

    let syncSw = null;
    if (t.controls.includes("speed")) {
      const strobe = type === "strobe";
      items.push(mk("speed", strobe ? "Flash speed" : "Speed", strobe ? (v) => `${Math.min(10, 1 + 9 * v).toFixed(1)} flashes a second` : speedWord,
        h("p", { class: "hint", id: "speed-hint" }, "")));
    }
    if (t.controls.includes("depth")) items.push(mk("depth", "How deep the dip goes", pctWord));
    if (t.controls.includes("fade")) items.push(mk("fade", "Smoothness", (v) => (v < 0.1 ? "Sharp" : pctWord(v))));
    if (t.controls.includes("offset")) items.push(mk("offset", "Delay between groups", pctWord, h("p", { class: "hint" }, "Each group starts a little after the one before it. None means they move together.")));

    // Colours
    let colorsEl = null;
    if (t.controls.includes("colors")) {
      colorsEl = h("div", { class: "colors" });
      items.push(h("div", { class: "field ctl-wide" }, h("div", { class: "field-head" }, h("span", null, "Colours")), colorsEl,
        h("p", { class: "hint" }, "Leave this empty to use the colours of the current look.")));
    }

    // Groups and direction
    let groupBtns = null, dirSeg = null, orderNote = null;
    if (t.controls.includes("groups")) {
      groupBtns = state.groups.slice().sort((a, b) => GROUP_ORDER.indexOf(a.id) - GROUP_ORDER.indexOf(b.id)).map((g) =>
        h("button", { class: "btn", type: "button", "aria-pressed": "false", "data-id": g.id, onclick: () => {
          const cur = store.live.effect.params.groups.slice();
          const next = cur.includes(g.id) ? cur.filter((x) => x !== g.id) : [...cur, g.id];
          if (!next.length) return toast("Keep at least one group in the effect.");
          cmd("effect.set", { type, params: { groups: next } }).catch(failure);
        } }, g.name));
      dirSeg = segmented({ label: "Order", options: [{ value: false, label: "Forward" }, { value: true, label: "Reverse" }], value: false,
        onSelect: (v) => cmd("effect.set", { type, params: { reverse: v } }).catch(failure) });
      orderNote = h("p", { class: "hint" }, "");
      items.push(h("div", { class: "field ctl-wide" }, h("div", { class: "field-head" }, h("span", null, "Which lights")),
        h("div", { class: "row wrap" }, groupBtns), h("div", { class: "row wrap", style: { marginTop: "8px" } }, dirSeg), orderNote));
    }

    // Tempo
    const bpmNum = h("div", { class: "bpm" }, "100");
    const bpmIn = h("input", { class: "input num", type: "number", min: 30, max: 240, step: 1, "aria-label": "Beats per minute", value: 100 });
    bpmIn.addEventListener("change", () => cmd("tempo.set", { bpm: Number(bpmIn.value) }).catch(failure));
    const sync = t.controls.includes("sync");
    if (sync) syncSw = switchEl({ label: "Follow the tempo", checked: false, onToggle: (v) => cmd("effect.set", { type, params: { sync: v } }).catch(failure) });
    const tempo = h("section", { class: "card ctl-wide" },
      h("div", { class: "row spread wrap" },
        h("div", null, h("h3", null, "Tempo"), h("p", { class: "hint" }, "Tap along with the music. The effect can follow the beat.")),
        sync ? h("label", { class: "row" }, h("span", null, "Follow the tempo"), syncSw) : null),
      h("div", { class: "row wrap", style: { marginTop: "12px", gap: "16px" } }, bpmNum, h("span", { class: "muted" }, "beats per minute"),
        h("button", { class: "btn primary tap", type: "button", onclick: () => cmd("tempo.tap", {}).catch(failure) }, "Tap", kbd("tap")),
        h("label", { class: "row" }, h("span", { class: "small" }, "Type it"), bpmIn)));

    const warn = type === "strobe" ? h("div", { class: "warn", role: "note" }, h("b", null, "Photosensitivity warning. "),
      "Flashing can trigger seizures in some people. Use it briefly, tell the room first, and keep it to a few seconds. The fastest Lumen will flash is 10 times a second.") : null;

    panel.replaceChildren(
      h("section", { class: "card stack" }, h("div", null, h("h2", null, t.label), h("p", { class: "sub" }, t.blurb)), warn, h("div", { class: "controls" }, items)),
      tempo);

    const swatchChip = (hex, i, params) => h("span", { class: "cwrap" },
      h("label", { class: "cchip", style: { background: hex }, title: "Change colour" },
        h("input", { type: "color", value: hex, "aria-label": `Colour ${i + 1}`, onchange: (e) => { const c = params.colors.slice(); c[i] = e.target.value; cmd("effect.set", { type, params: { colors: c } }).catch(failure); } })),
      h("button", { class: "x", type: "button", "aria-label": `Remove colour ${i + 1}`, onclick: () => { const c = params.colors.slice(); c.splice(i, 1); cmd("effect.set", { type, params: { colors: c } }).catch(failure); } }, "×"));

    return {
      update(params, live) {
        for (const [key, f] of Object.entries(fields)) {
          const v = Number(params[key]);
          f.sl.set(Math.round(v * 100));
          f.val.textContent = f.fmt(v);
        }
        const sh = panel.querySelector("#speed-hint");
        if (fields.speed) { fields.speed.sl.disable(!!params.sync); if (sh) sh.textContent = params.sync ? "Following the tempo, so speed is set by the beats per minute below." : ""; }
        if (syncSw) syncSw.set(params.sync);
        if (!document.activeElement || document.activeElement !== bpmIn) bpmIn.value = Math.round(live.tempo);
        bpmNum.textContent = Math.round(live.tempo);
        if (colorsEl && !colorsEl.contains(document.activeElement)) {
          const key = params.colors.join();
          if (colorsEl.dataset.key !== key) {
            colorsEl.dataset.key = key;
            colorsEl.replaceChildren(...[...params.colors.map((c, i) => swatchChip(c, i, params)),
              params.colors.length < 6 ? h("button", { class: "btn", type: "button", onclick: () => cmd("effect.set", { type, params: { colors: [...params.colors, "#ffffff"] } }).catch(failure) }, "Add colour") : null,
              params.colors.length ? h("button", { class: "btn quiet", type: "button", onclick: () => cmd("effect.set", { type, params: { colors: [] } }).catch(failure) }, "Use the look's colours") : null].filter(Boolean));
          }
        }
        if (groupBtns) {
          for (const b of groupBtns) b.setAttribute("aria-pressed", String(params.groups.includes(b.dataset.id)));
          dirSeg.set(!!params.reverse);
          const names = (params.reverse ? GROUP_ORDER.slice().reverse() : GROUP_ORDER).filter((i) => params.groups.includes(i))
            .map((i) => store.state.groups.find((g) => g.id === i)).filter(Boolean).map((g) => g.name);
          const perFixture = store.state.groups.some((g) => params.groups.includes(g.id) && g.fixtures && g.fixtures.length);
          orderNote.textContent = perFixture
            ? `Order: light by light, ${params.reverse ? "right to left" : "left to right"}, by where each one stands in Setup.`
            : `Order: ${names.join(", then ")}.`;
        }
      },
    };
  }

  const idle = h("div", { class: "card empty" }, h("h3", null, "No effect is running"), h("p", null, "Pick one above to start it. You can change how it moves while it plays."));

  root.append(
    h("div", { class: "page-head" }, h("div", null, h("h1", null, "Effects"), h("p", { class: "sub" }, "Moving colour and brightness on top of the current look. Effects fade in and out over the Transition time. Anything you set by hand on Home still wins.")), stopBtn),
    h("div", { class: "stack" }, cardsEl, panel, idle));

  function sync(live) {
    const active = live.effect.active;
    for (const b of cardsEl.children) b.setAttribute("aria-pressed", String(b.dataset.type === active));
    stopBtn.hidden = !active;
    idle.hidden = !!active;
    panel.hidden = !active;
    if (active !== builtFor) {
      builtFor = active;
      ctl = active ? buildPanel(store.state, active) : null;
    }
    if (ctl) ctl.update(live.effect.params, live);
  }

  return {
    onState(state) {
      buildCards(state, store.live && store.live.effect.active);
      builtFor = undefined;
      if (store.live) sync(store.live);
    },
    onLive(live) { sync(live); },
  };
}
