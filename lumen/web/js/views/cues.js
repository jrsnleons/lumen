// Cues: the run sheet editor. A tracking cuelist: each cue records only what it changes.
import Sortable from "../../vendor/sortable.js";
import { cmd } from "../api.js";
import { h, icon, failure, emptyState, sheet, toast, field, secs } from "../ui.js";
import { S, ownedOf, describeBlock, look, mainCuelist, groupLabel } from "../data.js";
import { lensStrip } from "../lens.js";
import { curveEditor, curveLabel } from "../curve.js";
import { recordSheet } from "../sheets.js";

let viewing = null, selected = null;

export function mount(root, ctx) {
  const lists = S().cuelists;
  let cl = lists.find((c) => c.id === viewing) || mainCuelist();
  viewing = cl.id;
  let cue = cl.cues.find((c) => c.id === selected) || null;
  const trigText = (t) => (t.mode === "go" ? "Wait for GO" : t.mode === "follow" ? `Follow + ${t.wait} s` : `At ${t.at}`);

  const side = h("aside", null, h("h3", { class: "sect-title", style: { padding: "12px 12px 0" } }, "Cuelists"),
    lists.map((c) => h("button", { type: "button", class: "lib-row", "aria-pressed": String(c.id === cl.id), style: { height: "auto", padding: "8px 12px", gridTemplateColumns: "1fr" }, onclick: () => { viewing = c.id; selected = null; ctx.remount(); } },
      h("span", null, h("strong", null, c.name), c.id === S().main_cuelist ? " (main)" : "", h("br"), h("span", { class: "small" }, `${c.cues.length} cue${c.cues.length === 1 ? "" : "s"}`)))),
    h("div", { class: "panel btn-row" },
      h("button", { type: "button", class: "btn", onclick: newList }, icon("plus"), "New cuelist"),
      cl.id !== S().main_cuelist ? h("button", { type: "button", class: "btn", onclick: () => cmd("cuelist.main", { id: cl.id }).catch(failure) }, "Make main") : null,
      lists.length > 1 ? h("button", { type: "button", class: "btn danger", onclick: () => confirmDelete() }, icon("trash"), "Delete") : null));

  const tbody = h("tbody");
  const rowEls = new Map();
  cl.cues.forEach((c, i) => {
    const tr = h("tr", { class: "rowbtn", "data-id": c.id, tabindex: 0, "aria-selected": String(cue && cue.id === c.id), onclick: () => { selected = c.id; ctx.remount(); },
      onkeydown: (e) => { if (e.key === "Enter") { selected = c.id; ctx.remount(); } } },
    h("td", null, h("span", { class: "drag", "aria-hidden": "true", style: { cursor: "grab", color: "var(--t3)" } }, icon("drag"))),
    h("td", { class: "num" }, c.number), h("td", null, c.name), h("td", null, trigText(c.trigger)),
    h("td", { class: "num" }, c.fade_in == null ? "Global" : c.fade_in + " s"), h("td", { class: "num" }, c.fade_out == null ? "Same" : c.fade_out + " s"),
    h("td", null, curveLabel(c.curve)), h("td", null, lensStrip(ownedOf(c))), h("td", { class: "muted" }, c.note));
    tr.classList.toggle("sel", !!cue && cue.id === c.id);
    rowEls.set(c.id, tr);
    tbody.append(tr);
  });
  Sortable.create(tbody, { handle: ".drag", animation: 0, onEnd: () => cmd("cue.order", { cuelist: cl.id, ids: [...tbody.children].map((r) => r.dataset.id) }).catch(failure) });

  const table = cl.cues.length
    ? h("div", { style: { overflow: "auto" } }, h("table", { class: "tbl cues", "aria-label": `${cl.name} cues` },
      h("thead", null, h("tr", null, ["", "#", "Name", "Trigger", "Fade in", "Fade out", "Curve", "Contents", "Note"].map((t, i) => h("th", { class: i === 1 || i === 4 || i === 5 ? "num" : "" }, t)))), tbody))
    : emptyState(`${cl.name} has no cues.`, "Press Record while this list is open to add the first, or add an empty cue.", h("button", { type: "button", class: "btn go", onclick: () => recordSheet(ctx.page) }, "Record the first cue"));
  const toolbar = h("div", { class: "pagebar", style: { padding: "12px" } }, h("strong", null, cl.name),
    h("button", { type: "button", class: "btn", onclick: addCue }, icon("plus"), "Add empty cue"),
    h("button", { type: "button", class: "btn", onclick: () => cmd("cue.go", { cuelist: cl.id }).catch(failure) }, "GO"));

  const insp = h("aside", { class: "insp" });
  function inspDraw() {
    insp.replaceChildren();
    if (!cue) { insp.append(h("p", { class: "muted" }, "Select a cue to edit it. Changes apply when you press Save cue.")); return; }
    const d = JSON.parse(JSON.stringify(cue));
    const i = (key, props = {}) => h("input", { class: "input", "data-fid": "cue-" + key, "aria-label": key, ...props });
    const number = i("Number", { type: "number", step: 0.5, value: d.number, "aria-label": "Cue number" });
    const name = i("Name", { type: "text", value: d.name, maxlength: 60, "aria-label": "Cue name" });
    const mode = h("select", { class: "input", "aria-label": "Trigger" }, [["go", "Wait for GO"], ["follow", "Follow previous"], ["time", "At time"]].map(([v, l]) => h("option", { value: v, selected: v === d.trigger.mode }, l)));
    const wait = i("Wait", { type: "number", min: 0, step: 0.5, value: d.trigger.wait, "aria-label": "Wait seconds" });
    const at = i("At", { type: "time", step: 1, value: d.trigger.at, "aria-label": "Time of day" });
    const sync = () => { wait.parentElement.hidden = mode.value !== "follow"; at.parentElement.hidden = mode.value !== "time"; };
    const fin = i("Fade in", { type: "number", min: 0, step: 0.5, value: d.fade_in ?? "", placeholder: "Global", "aria-label": "Fade in seconds" });
    const fout = i("Fade out", { type: "number", min: 0, step: 0.5, value: d.fade_out ?? "", placeholder: "Same as in", "aria-label": "Fade out seconds" });
    const delay = i("Delay", { type: "number", min: 0, step: 0.5, value: d.delay, "aria-label": "Delay seconds" });
    const cfade = i("Colour fade", { type: "number", min: 0, step: 0.5, value: d.colour_fade ?? "", placeholder: "Same as in", "aria-label": "Colour fade seconds" });
    const note = i("Note", { type: "text", value: d.note, maxlength: 200, "aria-label": "Note" });
    const ed = curveEditor({ value: d.curve, onChange: (c) => (d.curve = c) });
    const contents = h("ul", { style: { margin: 0, paddingLeft: "16px" } });
    const drawContents = () => {
      contents.replaceChildren();
      d.items.forEach((it, idx) => {
        const text = it.look ? `Look: ${(look(it.look) || { name: "(deleted)" }).name}` : describeBlock(it);
        contents.append(h("li", null, text, " ", h("button", { type: "button", class: "btn quiet", style: { height: "20px", padding: "0 4px" }, "aria-label": `Remove ${text}`, onclick: () => { d.items.splice(idx, 1); drawContents(); } }, icon("close", 12))));
      });
      for (const f of d.effects) contents.append(h("li", null, `Effect: ${f.name} on ${groupLabel(f.targets)}`));
      if (!contents.children.length) contents.append(h("li", { class: "muted", style: { listStyle: "none", marginLeft: "-16px" } }, "This cue records nothing, so lights stay as they are."));
    };
    drawContents();
    const addLook = h("select", { class: "input", "aria-label": "Add a look to this cue", onchange: () => { if (addLook.value) { d.items.push({ look: addLook.value }); addLook.value = ""; drawContents(); } } },
      h("option", { value: "" }, "Add a look…"), S().palettes.looks.map((l) => h("option", { value: l.id }, l.name)));
    const before = new Map();
    for (const c of cl.cues) { if (c.number >= d.number) break; for (const f of c.effects || []) before.set(f.id, f.name); }
    const rel = h("div", { class: "stack", style: { gap: "4px" } }, [...before].map(([id, nm]) => h("label", { class: "row" }, h("input", { type: "checkbox", class: "switch", checked: d.releases.includes(id), "data-rel": id }), `Releases ${nm}`)));
    mode.onchange = sync;
    insp.append(h("h3", null, `Cue ${cue.number}`),
      h("div", { class: "cue-fields" }, field("Number", number), field("Name", name)),
      h("div", { class: "cue-fields" }, field("Trigger", mode), field("Wait (s)", wait), field("Time", at)),
      h("div", { class: "cue-fields" }, field("Fade in (s)", fin), field("Fade out (s)", fout), field("Delay (s)", delay), field("Colour fade (s)", cfade)),
      h("div", { class: "field" }, h("span", { class: "flabel" }, "Curve"), ed.el),
      h("div", { class: "field" }, h("span", { class: "flabel" }, "Contents"), contents, addLook),
      before.size ? h("div", { class: "field" }, h("span", { class: "flabel" }, "Releases"), rel) : null,
      field("Note", note),
      h("div", { class: "btn-row" },
        h("button", { type: "button", class: "btn go", onclick: save }, "Save cue"),
        h("button", { type: "button", class: "btn", onclick: () => cmd("cue.jump", { cuelist: cl.id, index: cl.cues.indexOf(cue) }).catch(failure) }, "Go to this cue"),
        h("button", { type: "button", class: "btn danger", onclick: () => cmd("cue.delete", { cuelist: cl.id, id: cue.id }).then(() => { selected = null; }).catch(failure) }, icon("trash"), "Delete")));
    sync();
    async function save() {
      const num = (el) => (el.value === "" ? null : Number(el.value));
      Object.assign(d, { number: Number(number.value), name: name.value, fade_in: num(fin), fade_out: num(fout), delay: Number(delay.value) || 0, colour_fade: num(cfade), note: note.value });
      d.trigger = { mode: mode.value, wait: Number(wait.value) || 0, at: at.value.length === 5 ? at.value + ":00" : at.value };
      d.releases = [...insp.querySelectorAll("[data-rel]")].filter((x) => x.checked).map((x) => x.dataset.rel);
      try { await cmd("cue.save", { cuelist: cl.id, cue: d }); toast("Cue saved."); } catch (e) { failure(e); }
    }
  }
  function addCue() {
    const n = Math.max(0, ...cl.cues.map((c) => c.number)) + 1;
    cmd("cue.save", { cuelist: cl.id, cue: { number: n, name: "New cue", trigger: { mode: "go" } } }).then((r) => { selected = r.id; }).catch(failure);
  }
  function newList() {
    const name = h("input", { class: "input", type: "text", maxlength: 40, "aria-label": "Cuelist name", autofocus: true });
    sheet({ title: "New cuelist", body: field("Name", name), actions: [{ label: "Cancel" }, { label: "Create", kind: "go", onClick: async () => { try { const r = await cmd("cuelist.save", { name: name.value }); viewing = r.id; selected = null; } catch (e) { failure(e); return false; } } }] });
  }
  function confirmDelete() {
    sheet({ title: `Delete ${cl.name}?`, body: h("p", null, "Its cues are removed. This cannot be undone."), actions: [{ label: "Cancel" }, { label: "Delete", kind: "danger", onClick: () => cmd("cuelist.delete", { id: cl.id }).then(() => { viewing = null; }).catch((e) => { failure(e); return false; }) }] });
  }
  root.append(h("div", { class: "cols left" }, side, h("div", null, toolbar, table), insp));
  inspDraw();
  return {
    update(live) {
      const st = live.cuelists[cl.id];
      cl.cues.forEach((c, i) => { const tr = rowEls.get(c.id); if (tr) tr.classList.toggle("cur", !!st && st.index === i); });
    },
  };
}
