// Live: the stage, the button pages in frames, and the palettes beside them.
import Sortable from "../../vendor/sortable.js";
import { cmd } from "../api.js";
import { h, segmented, keycap, prettyKey, icon, failure, emptyState, popover, secs } from "../ui.js";
import { S, L, keysFor, ownedOf, colourCss, colourOf, frameOf, isOperator } from "../data.js";
import { stage, lensStrip } from "../lens.js";
import { withStrobe, recordSheet } from "../sheets.js";

export function mount(root, ctx) {
  const st = stage();
  let page = S().pages.find((p) => p.id === ctx.page) || S().pages[0];
  ctx.page = page.id;
  const gridHost = h("div");
  const tabs = segmented({ label: "Page", value: page.id, options: S().pages.map((p, i) => ({ value: p.id, label: p.name, title: `${p.name} (Alt+${i + 1})` })), onSelect: (v) => setPage(v) });
  ctx.setPage = (v) => { tabs.set(v); setPage(v); };
  const buttons = new Map();

  function setPage(id) {
    page = S().pages.find((p) => p.id === id);
    ctx.page = id;
    drawGrid();
    if (L()) update(L());
  }
  function drawGrid() {
    buttons.clear();
    gridHost.replaceChildren();
    if (page.slots.every((b) => !b)) gridHost.append(emptyState("This page has no buttons.", "Select lights, set them, then press Record."));
    for (let r = 0; r < 4; r++) {
      const row = page.slots.slice(r * 8, r * 8 + 8);
      const fb = row.find(Boolean);
      const fr = fb ? frameOf(fb) : null;
      const grid = h("div", { class: "grid8", "data-row": r });
      row.forEach((b, c) => grid.append(button(b, r * 8 + c, r, c)));
      if (fr) gridHost.append(h("div", { class: "frame-label" }, `${fr.name}${fr.note ? " · " + fr.note : ""}`));
      else if (fb) gridHost.append(h("div", { class: "frame-label" }, "Free buttons"));
      gridHost.append(grid);
      Sortable.create(grid, { group: "slots", animation: 0, filter: ".empty", draggable: ".pbtn:not(.empty)", onEnd: (e) => {
        if (e.to === e.from && e.oldIndex === e.newIndex) return;
        const from = Number(e.item.dataset.slot);
        const to = Number(e.to.dataset.row) * 8 + e.newIndex;
        cmd("live.button.move", { page: page.id, from, to }).catch(failure);
      } });
    }
  }
  function button(b, slot, r, c) {
    if (!b) return h("div", { class: "pbtn empty", "data-slot": slot, "aria-hidden": "true" });
    const key = r === 0 ? keysFor("btn" + (c + 1))[0] : r === 1 ? keysFor("btn_r2_" + (c + 1))[0] : null;
    const strobe = b.effects.some((f) => f.template === "strobe");
    const fade = b.fade == null ? S().settings.transition : b.fade;
    const bar = h("i", { class: "bar", style: { width: "0%" } });
    const el = h("button", { type: "button", class: "pbtn", "data-slot": slot, "aria-pressed": "false", title: `${b.name}. Right-click for options.`,
      oncontextmenu: (e) => { e.preventDefault(); optionsMenu(el, b, slot, page.id); } },
    h("span", { class: "name" }, b.name), lensStrip(ownedOf(b)), h("span", { class: "meta" }, h("span", { class: "fade" }, b.momentary ? "Hold" : secs(fade)), key ? keycap(prettyKey(key)) : null), bar);
    if (b.momentary) {
      el.addEventListener("pointerdown", (e) => { el.setPointerCapture(e.pointerId); cmd("live.flash", { id: b.id, on: true }).catch(failure); });
      const up = () => cmd("live.flash", { id: b.id, on: false }).catch(() => {});
      el.addEventListener("pointerup", up);
      el.addEventListener("pointercancel", up);
      el.addEventListener("keydown", (e) => { if ((e.key === " " || e.key === "Enter") && !e.repeat) { e.preventDefault(); cmd("live.flash", { id: b.id, on: true }).catch(failure); } });
      el.addEventListener("keyup", (e) => { if (e.key === " " || e.key === "Enter") up(); });
    } else {
      el.addEventListener("click", () => withStrobe("live.press", { id: b.id }, strobe && !L().pbs[b.id]).catch(failure));
    }
    buttons.set(b.id, { el, bar });
    return el;
  }

  let kind = "colour";
  const chipHost = h("div", { class: "chips" });
  const pal = segmented({ label: "Palette type", value: kind, options: [["looks", "Looks"], ["colour", "Colour"], ["intensity", "Intensity"], ["motion", "Motion"]].map(([v, l]) => ({ value: v, label: l })), onSelect: (v) => { kind = v; drawChips(); } });
  function drawChips() {
    chipHost.replaceChildren();
    const list = S().palettes[kind];
    if (!list.length) chipHost.append(emptyState("Nothing here yet.", kind === "motion" ? "Start an effect on the Effects screen and save it as Motion." : "Add one from the Program screen."));
    for (const p of list) {
      let sw;
      if (kind === "colour") sw = h("span", { class: "sw", style: { background: colourCss(p.hex, p.white) } });
      else if (kind === "intensity") sw = h("span", { class: "sw", style: { background: `rgba(245,245,247,${Math.max(0.08, p.value)})` } });
      else if (kind === "motion") sw = h("span", { class: "row small" }, icon(S().templates[p.template].glyph), S().templates[p.template].label);
      else sw = h("span", { class: "row", style: { gap: "2px" } }, ...["centre", "sides", "floor"].map((g) => {
        const b = p.blocks.find((x) => x.pars.some((q) => S().groups.find((gg) => gg.id === g).pars.includes(q)));
        const c = b && colourOf(b.colour);
        return h("i", { class: "sw", style: { flex: 1, background: c ? colourCss(c.hex, c.white) : "var(--s3)" } });
      }));
      chipHost.append(h("button", { type: "button", class: "chip" + (kind === "motion" ? " wide" : ""), title: kind === "looks" ? `Bring up ${p.name}` : `Apply ${p.name} to the selection`,
        onclick: () => {
          if (kind === "looks") return cmd("live.press", { id: "look-" + p.id }).catch(failure);
          withStrobe("prog.palette", { kind, id: p.id }, kind === "motion" && p.template === "strobe").catch(failure);
        } }, sw, h("span", { class: "nm" }, p.name)));
    }
  }
  const prog = h("div", { class: "panel" });
  function drawProg(live) {
    prog.replaceChildren(h("h3", { class: "sect-title" }, "Programmer"));
    if (live.prog.empty && !live.selection.length) { prog.append(h("p", { class: "muted" }, "Programmer is empty. Click a light or a group to start.")); return; }
    prog.append(h("p", null, `${live.selection.length} selected, ${live.prog.values} with changes${live.prog.fx ? ", " + live.prog.fx + " effect" + (live.prog.fx > 1 ? "s" : "") : ""}.`),
      h("div", { class: "btn-row", style: { marginTop: "8px" } },
        h("button", { type: "button", class: "btn", onclick: () => cmd("prog.clear").catch(failure) }, "Clear", keycap(prettyKey(keysFor("clear")[0]))),
        h("button", { type: "button", class: "btn go", onclick: () => recordSheet(ctx.page) }, icon("record"), "Record", keycap(prettyKey(keysFor("record")[0])))));
  }
  let lastProg = "";

  drawGrid();
  drawChips();
  root.append(h("div", { class: "cols" },
    h("div", null, st.el, h("div", { class: "pagebar" }, h("strong", null, "Live"), tabs), gridHost),
    h("aside", null, h("div", { class: "panel" }, pal), chipHost, prog)));

  function update(live) {
    st.update(live);
    for (const [id, { el, bar }] of buttons) {
      const s = live.pbs[id];
      const on = !!(s && !s.off && !s.releasing && s.w > 0);
      el.classList.toggle("active", on);
      el.setAttribute("aria-pressed", on);
      bar.style.width = s && s.w > 0 && s.w < 1 && !s.releasing ? Math.round(s.w * 100) + "%" : "0%";
    }
    const sig = JSON.stringify([live.selection.length, live.prog]);
    if (sig !== lastProg) { lastProg = sig; drawProg(live); }
  }
  return { update };
}

function optionsMenu(anchor, b, slot, page) {
  if (!isOperator()) return;
  const name = h("input", { class: "input", type: "text", value: b.name, maxlength: 40, "aria-label": "Button name" });
  const vol = h("input", { type: "checkbox", class: "switch", checked: !!b.volunteer, "aria-label": "Show to volunteers" });
  const pri = h("select", { class: "input", "aria-label": "Priority" }, ["base", "normal", "high"].map((v) => h("option", { value: v, selected: v === b.priority }, v[0].toUpperCase() + v.slice(1))));
  const fade = h("input", { class: "input num", type: "number", min: 0, max: 60, step: 0.5, value: b.fade ?? "", placeholder: "Global", "aria-label": "Fade in seconds" });
  const rel = h("input", { class: "input num", type: "number", min: 0, max: 60, step: 0.5, value: b.release, "aria-label": "Release fade seconds" });
  const field = (l, c) => h("label", { class: "field" }, h("span", { class: "flabel" }, l), c);
  const p = popover(anchor, h("div", { class: "stack", style: { width: "280px" } },
    field("Name", name),
    h("div", { class: "row" }, field("Priority", pri), field("Fade in (s)", fade), field("Release (s)", rel)),
    h("label", { class: "row" }, vol, "Show to volunteers"),
    h("div", { class: "row spread" },
      h("button", { type: "button", class: "btn danger", onclick: () => { p.close(); cmd("live.button.delete", { page, slot }).catch(failure); } }, icon("trash"), "Delete"),
      h("button", { type: "button", class: "btn go", onclick: async () => { try { await cmd("live.button.save", { page, slot, button: { name: name.value, priority: pri.value, volunteer: vol.checked, fade: fade.value, release: Number(rel.value) } }); p.close(); } catch (e) { failure(e); } } }, "Save"))));
}
