import { store, cmd } from "../api.js";
import { h, segmented, failure, toast, promptDialog, confirmDialog, customDialog } from "../ui.js";
import { rgbToHex, hexToRgb } from "../color.js";
import { kbd } from "../shortcuts.js";
import { fmtT } from "../fades.js";

function stripColor(spec) {
  if (!spec || spec.level <= 0.01) return "var(--off-light)";
  const [r, g, b] = hexToRgb(spec.color);
  const k = Math.pow(spec.level, 0.6);
  return rgbToHex(r * k, g * k, b * k);
}

export function mount(root) {
  const tiles = h("div", { class: "tiles" });
  const empty = h("div", { class: "empty card", hidden: true }, h("h3", null, "No looks yet"),
    h("p", null, "Set the lights the way you like them on Home, then tap Save current as a look."),
    h("button", { class: "btn", type: "button", onclick: restore }, "Bring back the built-in looks"));
  const restoreBtn = h("button", { class: "btn quiet", type: "button", onclick: restore }, "Restore built-in looks");

  async function restore() {
    try { const r = await cmd("look.restore_builtins", {}); toast(r.added ? `Restored ${r.added} built-in ${r.added === 1 ? "look" : "looks"}.` : "All built-in looks are already here."); } catch (e) { failure(e); }
  }

  async function saveCurrent() {
    const name = await promptDialog({ title: "Save current as a look", label: "Name", confirmText: "Save look" });
    if (!name) return;
    try { await cmd("look.save", { name }); toast(`Saved “${name}”.`); } catch (e) { failure(e); }
  }

  async function edit(look) {
    await customDialog((close) => {
      const input = h("input", { class: "input", type: "text", value: look.name, maxlength: 60, "aria-label": "Look name" });
      let custom = look.fade != null;
      const fadeIn = h("input", { class: "input num", type: "number", min: 0, max: 60, step: 0.5, value: look.fade ?? store.live.fades.transition, "aria-label": "Fade time for this look in seconds" });
      const fadeBox = h("div", { class: "row" }, fadeIn, h("span", { class: "small" }, "seconds"));
      const mode = segmented({ label: "Fade time", value: custom, options: [{ value: false, label: `Use global (${fmtT(store.live.fades.transition)})` }, { value: true, label: "Set for this look" }],
        onSelect: (v) => { custom = v; mode.set(v); fadeBox.hidden = !v; } });
      fadeBox.hidden = !custom;
      const act = async (fn) => { try { await fn(); close(true); } catch (e) { failure(e); } };
      return h("form", { onsubmit: (e) => { e.preventDefault(); const n = input.value.trim(); if (n) act(() => cmd("look.update", { id: look.id, name: n, fade: custom ? Math.max(0, Math.min(60, Number(fadeIn.value) || 0)) : null })); } },
        h("h2", null, "Edit look"),
        h("label", { class: "field" }, h("span", { class: "small" }, "Name"), input),
        h("div", { class: "field" }, h("span", { class: "small" }, "Fade time when this look is recalled"), mode, fadeBox,
          h("span", { class: "hint" }, "Run sheet steps with their own time, and groups with a fade override, still use theirs.")),
        h("button", { class: "btn", type: "button", onclick: () => act(async () => { await cmd("look.update", { id: look.id, from_current: true }); toast(`“${look.name}” now matches the stage.`); }) }, "Replace with what the lights are doing now"),
        h("div", { class: "actions" },
          h("button", { class: "btn danger", type: "button", onclick: async () => {
            close(false);
            if (await confirmDialog({ title: `Delete “${look.name}”?`, body: "Run sheet steps that use this look will need another look.", confirmText: "Delete look" })) cmd("look.delete", { id: look.id }).catch(failure);
          } }, "Delete"),
          h("button", { class: "btn", type: "button", onclick: () => close(false) }, "Cancel"),
          h("button", { class: "btn primary", type: "submit" }, "Save")));
    });
  }

  root.append(
    h("div", { class: "page-head" },
      h("div", null, h("h1", null, "Looks"), h("p", { class: "sub" }, "A look is a saved set of colours and brightness for every group. Tap one to bring it up. The Transition time in the top bar sets how long it takes, unless the look has its own.")),
      h("button", { class: "btn primary", type: "button", onclick: saveCurrent }, "Save current as a look", kbd("save_look"))),
    h("div", { class: "stack" },
      tiles, empty, h("div", null, restoreBtn)));

  function build(state) {
    const looks = state.looks;
    empty.hidden = looks.length > 0;
    tiles.hidden = looks.length === 0;
    const have = new Set(looks.map((l) => l.id));
    restoreBtn.hidden = state.looks.length === 0 || ["warm-worship", "cool-white", "chill", "sunset", "party", "red-alert", "focus", "altar-call"].every((k) => have.has(k));
    tiles.replaceChildren(...looks.map((l, i) => {
      const strip = h("div", { class: "strip" }, ["sides", "center", "floor"].map((gid) => h("i", { style: { background: stripColor(l.groups[gid]) } })));
      const tile = h("div", { class: "tile", "data-id": l.id },
        h("button", { class: "recall", type: "button", "aria-label": `Bring up ${l.name}`, onclick: () => cmd("look.recall", { id: l.id }).catch(failure) },
          strip, i < 9 ? h("span", { class: "tile-key" }, kbd(`look${i + 1}`)) : null, h("div", { class: "meta" }, h("b", null, l.name), h("span", { class: "small status" }, ""))),
        h("div", { class: "foot" }, h("span", { class: "small fade-note" }, ""), h("button", { class: "btn quiet", type: "button", "aria-label": `Edit ${l.name}`, onclick: () => edit(l) }, "Edit")));
      tile.look = l;
      return tile;
    }));
  }

  return {
    onState(state) { build(state); if (store.live) this.onLive(store.live); },
    onLive(live) {
      for (const t of tiles.children) {
        const on = t.dataset.id === live.look_id;
        t.classList.toggle("on", on);
        t.querySelector(".status").textContent = on ? (live.fading ? "Fading in" : "On stage") : "";
        const f = t.look.fade;
        t.querySelector(".fade-note").textContent = f == null ? `Fade: global, ${fmtT(live.fades.transition)}` : `Fade: ${fmtT(f)}`;
      }
    },
  };
}
