// Setup: patch and output, groups, show defaults, keyboard, modes and PIN. Always drawn in the light theme.
import { cmd, dmxSubscribe } from "../api.js";
import { h, segmented, slider, toggle, keycap, prettyKey, failure, toast, sheet, field, icon } from "../ui.js";
import { S, L, keysFor } from "../data.js";
import { curveEditor } from "../curve.js";
import { setTheme } from "../shell.js";

const PANES = [["patch", "Patch & output"], ["groups", "Groups"], ["defaults", "Show defaults"], ["keys", "Keyboard"], ["follow", "Follow screen"], ["modes", "Modes & PIN"], ["backups", "Backups"]];
let pane = "patch";

export function mount(root, ctx) {
  const wrap = h("div", { class: "setup light" });
  const nav = h("nav", { "aria-label": "Setup sections" }, PANES.map(([id, label]) => h("button", { type: "button", "aria-current": String(id === pane), onclick: () => { pane = id; draw(); } }, label)));
  const content = h("div", { class: "pane" });
  wrap.append(nav, content);
  root.append(wrap);
  let upd = () => {}, dmxCb = null;

  function draw() {
    [...nav.children].forEach((b, i) => b.setAttribute("aria-current", String(PANES[i][0] === pane)));
    dmxSubscribe(pane === "patch");
    content.replaceChildren();
    upd = () => {};
    ({ patch, groups, defaults: showDefaults, keys, follow: followPane, modes, backups }[pane])();
    if (L()) upd(L());
  }

  function patch() {
    const o = L().output;
    const mode = S().rig.mode;
    const bad = o.mode === "hardware" && !o.connected;
    const card = h("div", { class: "outcard" + (bad ? " bad" : "") });
    const outText = h("p");
    card.append(h("h2", null, "Output"), outText);
    const chip = h("p", { class: "small mono" });
    const retry = h("button", { type: "button", class: "btn", onclick: () => cmd("setup.reconnect").catch(failure) }, "Try again");
    const prac = h("button", { type: "button", class: "btn", onclick: () => cmd("setup.output", { mode: "sim" }).catch(failure) }, "Use practice mode");
    const btns = h("div", { class: "btn-row" }, retry, prac);
    card.append(btns, chip);
    const sendTo = segmented({ label: "Send to", value: o.mode, options: [{ value: "hardware", label: "Real lights" }, { value: "sim", label: "Practice (lights do not change)" }], onSelect: (v) => cmd("setup.output", { mode: v }).catch(failure) });
    const plan = segmented({ label: "Address plan", value: mode, options: [{ value: "grouped", label: "Grouped (3 addresses, today)" }, { value: "individual", label: "Individual (19 addresses)" }], onSelect: (v) => cmd("setup.mode", { mode: v }).catch((e) => { failure(e); plan.set(S().rig.mode); }) });
    const rows = S().rig.units.map((u) => {
      const chs = S().rig.profiles[u.profile].map((c) => c.offset);
      const addr = mode === "individual"
        ? h("input", { class: "input num", type: "number", min: 1, max: 512, value: u.address, "aria-label": `${u.name} address`, onchange: (e) => cmd("setup.address", { par: u.id, address: Number(e.target.value) }).catch((er) => { failure(er); e.target.value = u.address; }) })
        : u.address;
      return h("tr", null, h("td", null, u.name + (u.pars.length > 1 ? ` (${u.pars.length} pars)` : "")), h("td", null, S().rig.profile_names[u.profile]), h("td", { class: "num addr" }, addr),
        h("td", { class: "num" }, `${u.address}–${u.address + Math.max(...chs)}`),
        h("td", null, h("button", { type: "button", class: "btn", onclick: () => cmd("setup.flash", { id: u.id }).then(() => toast(`Flashing ${u.name} for 2 seconds.`)).catch(failure) }, "Flash")));
    });
    const mon = h("div", { class: "dmx-mon", role: "img", "aria-label": "Live DMX values, channels 1 to 128" }, Array.from({ length: 128 }, (_, i) => h("i", { title: `Channel ${i + 1}` })));
    content.append(card,
      h("div", { class: "field" }, h("span", { class: "flabel" }, "Send to"), sendTo),
      h("p", { class: "small" }, "Only one controller can drive the lights. Turn off the Phoenix ST first."),
      h("h2", null, "Address plan"), plan,
      h("p", { class: "small" }, mode === "grouped" ? "Pars in each group share one address, so each group acts as one light." : "Set each par's address on its own menu before switching."),
      h("table", { class: "tbl", "aria-label": "Patch" }, h("thead", null, h("tr", null, ["Name", "Profile", "Address", "Channels", "Flash"].map((t, i) => h("th", { class: i === 2 || i === 3 ? "num" : "" }, t)))), h("tbody", null, rows)),
      h("h2", null, "DMX monitor"), mon, h("p", { class: "small" }, "Channels 1 to 128 as the adapter would send them. Strobe and program channels always read 0."));
    dmxCb = (arr) => { [...mon.children].forEach((c, i) => { c.style.opacity = String(0.15 + (arr[i] / 255) * 0.85); c.style.background = arr[i] ? "var(--t1)" : ""; }); };
    upd = (live) => {
      const o2 = live.output;
      const sim = o2.mode === "sim", down = o2.mode === "hardware" && !o2.connected;
      card.className = "outcard" + (down ? " bad" : "");
      outText.textContent = sim ? "Practice mode. Nothing is sent to the lights." : down ? (o2.message || "The USB adapter stopped responding.") : "Connected to the lights.";
      btns.hidden = !down;
      chip.textContent = `${o2.port || "no port"} · FTDI 0403:6001 · ${o2.fps} frames per second`;
      sendTo.set(o2.mode);
    };
  }

  function groups() {
    content.append(h("h2", null, "Groups"), h("p", { class: "muted" }, "A light can be in many groups. Make a new group on the Program screen: select lights, then Save group."),
      h("table", { class: "tbl", "aria-label": "Groups" }, h("thead", null, h("tr", null, ["#", "Name", "Lights", ""].map((t) => h("th", null, t)))), h("tbody", null, S().groups.map((g, i) => h("tr", null,
        h("td", { class: "num" }, i + 1), h("td", null, h("input", { class: "input", type: "text", value: g.name, maxlength: 30, "aria-label": `Name of group ${i + 1}`, onchange: (e) => cmd("group.rename", { id: g.id, name: e.target.value }).catch(failure) })),
        h("td", null, g.pars.map((p) => p.toUpperCase()).join(" ")), h("td", null, h("button", { type: "button", class: "btn danger", "aria-label": `Delete ${g.name}`, onclick: () => cmd("group.delete", { id: g.id }).catch(failure) }, icon("trash"))))))));
  }

  function showDefaults() {
    const tr = L().tr;
    const num = (label, key, max, hint) => field(label, slider({ label, min: 0, max: max * 10, value: tr[key] * 10, fmt: (v) => (v === 0 ? "Instant" : v / 10 + " s"), onChange: (v) => cmd("transition", { [key]: v / 10 }).catch(failure) }).el, hint);
    const bpm = h("input", { class: "input num", type: "number", min: 30, max: 240, value: L().bpm, "aria-label": "Tempo in BPM", onchange: (e) => cmd("tempo.set", { bpm: Number(e.target.value) }).catch(failure) });
    content.append(h("h2", null, "Show defaults"),
      num("Global transition", "transition", 20, "Used by Live buttons and cues without their own fade."),
      num("Programmer fade", "programmer_fade", 10, "Instant means a colour you pick appears at once."),
      num("Blackout fade out", "blackout_out", 10), num("Blackout fade in", "blackout_in", 10),
      field("Default curve", curveEditor({ value: tr.curve, onChange: (c) => cmd("transition", { curve: c }).catch(failure) }).el),
      field("Tempo (BPM)", bpm),
      field("Appearance", segmented({ label: "Appearance", value: document.documentElement.dataset.theme, options: [{ value: "dark", label: "Dark" }, { value: "light", label: "Light" }], onSelect: (v) => setTheme(v) }), "Dark is the default. Setup is always drawn light."));
  }

  function keys() {
    const groups = {};
    for (const a of S().key_actions) (groups[a.group] ||= []).push(a);
    content.append(h("div", { class: "row spread" }, h("h2", null, "Keyboard"), h("button", { type: "button", class: "btn", onclick: () => cmd("setup.keys", { reset: true }).catch(failure) }, "Reset all keys")),
      h("p", { class: "muted" }, "Volunteer mode only listens to Space, Shift+Space, 1 to 8, B and the up and down arrows."),
      ...Object.entries(groups).map(([g, list]) => keyTable(g, list)));
  }
  function keyTable(g, list) {
    const rows = list.map((a) => h("tr", null,
      h("td", null, a.label),
      h("td", null, keysFor(a.id).map((k) => keycap(prettyKey(k)))),
      h("td", null, h("button", { type: "button", class: "btn", "aria-label": `Change key for ${a.label}`, onclick: () => capture(a) }, "Change"))));
    return h("div", null, h("h3", { class: "sect-title" }, g), h("table", { class: "tbl", "aria-label": g + " keys" }, h("tbody", null, rows)));
  }
  function capture(a) {
    const out = h("p", { class: "mono" }, "Press the new key…");
    let binding = null;
    const s = sheet({ title: `Key for ${a.label}`, body: h("div", { class: "stack" }, out, h("p", { class: "small" }, "Press the combination you want. Escape cancels.")),
      actions: [{ label: "Cancel" }, { label: "Save key", kind: "go", onClick: async () => { if (!binding) return false; const map = { ...S().settings.keys, [a.id]: [binding] }; try { await cmd("setup.keys", { map }); } catch (e) { failure(e); return false; } } }] });
    s.el.addEventListener("keydown", (e) => {
      if (["Shift", "Control", "Alt", "Meta"].includes(e.key) || e.key === "Escape" || e.key === "Tab") return;
      e.preventDefault(); e.stopPropagation();
      let k = e.key === " " ? "Space" : e.key.length > 1 ? e.key : /^[a-z]$/i.test(e.key) ? e.key.toLowerCase() : e.code.replace(/^Key/, "");
      if (/^[0-9]$/.test(e.key) || e.altKey || e.shiftKey && !/^[a-z]$/i.test(e.key)) k = e.code.startsWith("Key") ? e.key.toLowerCase() : e.code;
      binding = [e.metaKey || e.ctrlKey ? "$mod" : null, e.altKey ? "Alt" : null, e.shiftKey ? "Shift" : null, k].filter(Boolean).join("+");
      out.textContent = prettyKey(binding);
    });
  }

  function followPane() {
    content.append(h("h2", null, "Follow screen"), h("p", null, "Follow reads a ProPresenter NDI output and tints the lights to match the slide. It lives on its own screen."),
      h("button", { type: "button", class: "btn go", onclick: () => ctx.go("follow") }, "Open Follow"));
  }

  function modes() {
    const pin = h("input", { class: "input num", type: "password", inputMode: "numeric", maxLength: 4, placeholder: S().settings.pin_set ? "Set" : "None", "aria-label": "Four digit PIN", autocomplete: "off" });
    const lan = toggle({ label: "Allow other devices (iPad)", checked: S().settings.lan, onChange: (v) => cmd("setup.settings", { lan: v }).then(() => toast("Restart Lumen for this to take effect.")).catch(failure) });
    content.append(h("h2", null, "Modes & PIN"),
      h("p", null, "Every browser opens as Volunteer. Volunteers see Quick and the run sheet, nothing else. Unlock by holding the lock button for 2 seconds, or with the PIN below."),
      field("Unlock PIN (4 digits, empty for none)", h("div", { class: "row" }, pin, h("button", { type: "button", class: "btn", onclick: () => cmd("setup.settings", { pin: pin.value }).then(() => toast(pin.value ? "PIN saved." : "PIN removed.")).catch(failure) }, "Save PIN"))),
      h("label", { class: "row" }, lan, "Let other devices on this network open Lumen"),
      S().network.url ? h("p", { class: "mono" }, S().network.url) : h("p", { class: "small" }, "Off. Only this Mac can open Lumen."),
      h("p", { class: "small" }, "Lock again with the lock button or the shortcut."));
  }

  function backups() {
    content.append(h("h2", null, "Backups"), h("p", null, "Lumen saves the show about a second after every change, with an atomic write, so a crash cannot leave half a file."),
      S().migrated_from ? h("p", null, `This show was converted from Lumen ${S().migrated_from}. The old file is kept as show.v${S().migrated_from}.json next to it.`) : null,
      h("button", { type: "button", class: "btn go", onclick: () => cmd("show.save").then(() => toast("Show saved.")).catch(failure) }, "Save now"));
  }

  draw();
  return { update: (live) => upd(live), dmx: (arr) => dmxCb && dmxCb(arr), destroy: () => dmxSubscribe(false) };
}
