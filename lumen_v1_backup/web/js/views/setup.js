import { store, cmd, on } from "../api.js";
import { h, segmented, switchEl, failure, toast, confirmDialog } from "../ui.js";
import { cameraPanel } from "../camera.js";

const CH_FIELDS = [
  ["dimmer", "Brightness"], ["red", "Red"], ["green", "Green"], ["blue", "Blue"], ["white", "White (leave empty if none)"],
];
const SAFE_FIELDS = [["strobe", "Strobe (kept off)"], ["mode", "Built-in program (kept off)"]];

function groupEditor(g) {
  const addr = h("input", { class: "input num", type: "number", min: 1, max: 512, value: g.address, "aria-label": `${g.name} starting address` });
  const inputs = {};
  const chField = (key, label, value) => {
    const inp = h("input", { class: "input num", type: "number", min: 1, max: 512, value: value == null ? "" : g.address + value, "aria-label": `${g.name}: ${label} channel` });
    inputs[key] = inp;
    return h("label", { class: "field" }, h("span", { class: "small" }, label), inp);
  };
  const other = h("input", { class: "input", type: "text", value: (g.map.other || []).map((o) => g.address + o).join(", "), "aria-label": `${g.name}: other channels that stay off` });
  let lastAddr = g.address;
  addr.addEventListener("input", () => {
    const next = Number(addr.value);
    if (!next) return;
    const d = next - lastAddr;
    for (const inp of Object.values(inputs)) if (inp.value !== "") inp.value = Number(inp.value) + d;
    other.value = other.value.split(",").map((x) => x.trim()).filter(Boolean).map((x) => Number(x) + d).join(", ");
    lastAddr = next;
  });

  async function save() {
    const a = Number(addr.value);
    const rel = (inp) => (inp.value === "" ? null : Number(inp.value) - a);
    const map = {};
    for (const [k] of [...CH_FIELDS, ...SAFE_FIELDS]) map[k] = rel(inputs[k]);
    map.other = other.value.split(",").map((x) => x.trim()).filter(Boolean).map((x) => Number(x) - a);
    try { await cmd("setup.group", { id: g.id, address: a, map }); toast(`Saved ${g.name}.`); } catch (e) { failure(e); }
  }

  return h("div", null,
    h("div", { class: "row wrap spread" },
      h("div", null, h("h3", null, g.name), h("p", { class: "small" }, `${g.hint}${g.count ? "" : ""}. Uses channels ${g.address} to ${g.address + Math.max(...[g.map.dimmer, g.map.red, g.map.green, g.map.blue, g.map.white, g.map.strobe, g.map.mode, ...(g.map.other || [])].filter((x) => x != null))}.`)),
      h("button", { class: "btn", type: "button", onclick: () => cmd("setup.flash", { id: g.id }).catch(failure) }, "Flash these lights")),
    h("div", { class: "map-grid", style: { marginTop: "12px" } },
      h("label", { class: "field" }, h("span", { class: "small" }, "Starting address"), addr),
    ),
    h("details", { class: "more" }, h("summary", null, "Channel layout"),
      h("div", { class: "stack", style: { paddingBottom: "8px" } },
        h("div", { class: "map-grid" }, CH_FIELDS.map(([k, l]) => chField(k, l, g.map[k]))),
        h("p", { class: "hint" }, "Strobe and program channels are always held at 0. At full they can turn these lights off completely."),
        h("div", { class: "map-grid" }, SAFE_FIELDS.map(([k, l]) => chField(k, l, g.map[k])),
          h("label", { class: "field" }, h("span", { class: "small" }, "Other channels kept off"), other)),
      )),
    h("div", { style: { marginTop: "4px" } }, h("button", { class: "btn", type: "button", onclick: save }, "Save changes")));
}

export function mount(root) {
  const sections = h("div", { class: "stack" });
  root.append(h("div", { class: "page-head" }, h("div", null, h("h1", null, "Setup"), h("p", { class: "sub" }, "You only need this when something is plugged in differently. Everything day to day is on the other screens."))), sections);

  // ----- adapter -----
  const dot = h("span", { class: "dot off" });
  const adMsg = h("p", null, "");
  const adSub = h("p", { class: "small" }, "");
  const modeSeg = segmented({ label: "Where the lights are controlled", options: [{ value: "hardware", label: "Real lights" }, { value: "sim", label: "Practice (no lights)" }], value: "hardware",
    onSelect: (v) => cmd("setup.output", { mode: v }).catch(failure) });
  const adapter = h("section", { class: "card stack" },
    h("h2", null, "Light adapter"),
    h("div", { class: "status-line" }, dot, h("div", null, adMsg, adSub)),
    h("div", { class: "row wrap" }, modeSeg, h("button", { class: "btn", type: "button", onclick: () => cmd("setup.reconnect", {}).then(() => toast("Looking for the adapter.")).catch(failure) }, "Reconnect")),
    h("p", { class: "hint" }, "Only one controller should drive the lights at a time. If the Phoenix controller is also plugged into the same line, set it to off or unplug it."));

  // ----- groups -----
  const groupsBox = h("div", { class: "list" });
  const groupsCard = h("section", { class: "card stack" }, h("h2", null, "Lights"),
    h("p", { class: "sub" }, "Each group is several lights sharing one address, so they change together. The address is the number set on the back of the lights."),
    groupsBox,
    h("div", null, h("button", { class: "btn quiet", type: "button", onclick: async () => { if (await confirmDialog({ title: "Reset addresses?", body: "Puts every group back to the layout that was measured on this rig.", confirmText: "Reset" })) cmd("setup.reset_groups", {}).catch(failure); } }, "Reset to the measured layout")));

  // ----- monitor -----
  let showAll = false;
  const monitor = h("div", { class: "monitor" });
  const allSeg = segmented({ label: "Channels to show", options: [{ value: false, label: "First 64" }, { value: true, label: "All 512" }], value: false, onSelect: (v) => { showAll = v; allSeg.set(v); buildMonitor(); } });
  const monitorCard = h("section", { class: "card stack" }, h("div", { class: "row wrap spread" }, h("h2", null, "What is being sent"), allSeg),
    h("p", { class: "sub" }, "Every channel Lumen sends, 0 to 255. Outlined boxes belong to a light group."), monitor,
    h("div", { class: "legend" }, h("span", null, "Brighter box means a higher value."), h("span", null, "Strobe and program channels should always read 0.")));
  let cells = [];
  function buildMonitor() {
    const used = new Map();
    for (const g of store.state.groups) {
      const m = g.map;
      const safe = new Set([m.strobe, m.mode, ...(m.other || [])].filter((x) => x != null));
      for (const [k, off] of Object.entries(m)) {
        if (k === "other") (off || []).forEach((o) => used.set(g.address + o, `${g.name}: unused, kept at 0`));
        else if (off != null) used.set(g.address + off, `${g.name}: ${k === "dimmer" ? "brightness" : k === "mode" ? "built-in program, kept at 0" : k === "strobe" ? "strobe, kept at 0" : k}`);
      }
      void safe;
    }
    const n = showAll ? 512 : 64;
    cells = [];
    for (let c = 1; c <= n; c++) {
      const span = h("span", null, "0");
      const el = h("div", { class: "cell" + (used.has(c) ? " used" : ""), title: `Channel ${c}${used.has(c) ? ` (${used.get(c)})` : ""}` }, span);
      cells.push([el, span]);
    }
    monitor.replaceChildren(...cells.map((c) => c[0]));
    paintMonitor();
  }
  function paintMonitor() {
    if (!store.dmx) return;
    const bytes = atob(store.dmx);
    for (let i = 0; i < cells.length; i++) {
      const v = bytes.charCodeAt(i);
      cells[i][0].style.setProperty("--v", (v / 255).toFixed(2));
      cells[i][0].classList.toggle("hi", v > 140);
      if (cells[i][1].textContent !== String(v)) cells[i][1].textContent = v;
    }
  }

  // ----- camera -----
  let cam = null;
  const camHost = h("input", { class: "input", type: "text", "aria-label": "Camera address", inputmode: "decimal", autocomplete: "off" });
  const camBox = h("div", { class: "cam-box" });
  const cameraCard = h("section", { class: "card stack" }, h("h2", null, "Camera view"),
    camBox,
    h("div", { class: "row wrap" }, h("label", { class: "field grow" }, h("span", { class: "small" }, "Camera address"), camHost),
      h("button", { class: "btn", type: "button", onclick: () => cmd("setup.settings", { camera_host: camHost.value }).then(() => { toast("Camera address saved."); if (cam) { cam.destroy(); cam = cameraPanel(); camBox.replaceChildren(cam); } }).catch(failure) }, "Save address")));

  // ----- network -----
  const lanNote = h("p", { class: "hint" }, "");
  const lanSw = switchEl({ label: "Let other devices open Lumen", checked: false, onToggle: (v) => cmd("setup.settings", { lan: v }).catch(failure) });
  const netCard = h("section", { class: "card stack" }, h("h2", null, "Other devices"),
    h("div", { class: "row spread" }, h("div", { class: "grow" }, h("h3", null, "Let an iPad or phone on this network open Lumen"), lanNote), lanSw));

  sections.append(adapter, groupsCard, monitorCard, cameraCard, netCard);

  let builtKey = "";
  const unsubs = [];
  cmd("dmx.subscribe", { on: true }).catch(() => {});
  unsubs.push(on("dmx", paintMonitor));

  return {
    onState(state) {
      const key = JSON.stringify([state.groups, showAll]);
      if (key !== builtKey) {
        builtKey = key;
        groupsBox.replaceChildren(...state.groups.map(groupEditor));
        buildMonitor();
      }
      if (document.activeElement !== camHost) camHost.value = state.settings.camera_host;
      if (!cam) { cam = cameraPanel(); camBox.replaceChildren(cam); }
      lanSw.set(state.settings.lan);
      lanNote.textContent = state.settings.lan
        ? `Open ${state.network.url || "this computer's address"} on the other device. Anyone on this Wi-Fi can then control the lights. The change takes effect the next time Lumen starts.`
        : "Off. Only this computer can open Lumen. Turning it on takes effect the next time Lumen starts.";
      if (store.live) this.onLive(store.live);
    },
    onLive(live) {
      const o = live.output;
      dot.classList.toggle("off", !o.connected);
      adMsg.textContent = o.message;
      adSub.textContent = o.mode === "hardware" ? (o.port ? `Adapter: ${o.port}` : "Looking for an adapter every 2 seconds.") : "Switch to Real lights when the adapter is plugged in.";
      modeSeg.set(o.mode);
    },
    destroy() {
      cmd("dmx.subscribe", { on: false }).catch(() => {});
      unsubs.forEach((u) => u());
      if (cam) cam.destroy();
    },
  };
}
