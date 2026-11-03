// The Volunteer run-sheet screen: the Looks and Moving looks marked for volunteers, the cue list, GO and Back.
import { cmd, cmdThrottled } from "../api.js";
import { h, slider, segmented, failure } from "../ui.js";
import { movingSection } from "../moving.js";
import { S, mainCuelist, colourOf, colourCss, group, look, allButtons } from "../data.js";

export function mount(root) {
  const cl = mainCuelist();
  const btns = allButtons().filter(({ b }) => b.volunteer && b.kind === "look").slice(0, 8);
  const tiles = new Map();
  const grid = h("div", { class: "looks-grid" }, btns.map(({ b }) => {
    const l = look(b.items[0].look);
    const bars = ["centre", "sides", "floor"].map((gid) => {
      const blk = l && l.blocks.find((x) => x.pars.some((p) => group(gid).pars.includes(p)));
      const c = blk && colourOf(blk.colour);
      return h("i", { style: { background: c ? colourCss(c.hex, c.white) : "var(--s3)" } });
    });
    const t = h("button", { type: "button", class: "look-tile", "aria-pressed": "false", onclick: () => cmd("live.press", { id: b.id, stop_moving: true }).catch(failure) }, h("span", { class: "bars", "aria-hidden": "true" }, bars), b.name);
    tiles.set(b.id, t);
    return t;
  }));
  const moving = movingSection({ tall: true, titleTag: "h1" });
  const rows = cl.cues.map((c, i) => h("li", { class: "run-row", style: { listStyle: "none" } }, h("span", { class: "mono small" }, c.number), h("span", null, c.name), h("span", { class: "tag" })));
  const prompt = h("p", { class: "muted", style: { fontSize: "15px", marginTop: "12px" } });
  const go = h("button", { type: "button", class: "gobtn vol-go", onclick: () => cmd("cue.go").catch(failure) }, "GO");
  const back = h("button", { type: "button", class: "btn vol-back", onclick: () => cmd("cue.back").catch(failure) }, "Back");
  const chips = segmented({ label: "Transition time", size: "tall", value: "2", options: [{ value: "0", label: "Snap" }, ...[0.5, 1, 2, 5].map((v) => ({ value: String(v), label: v + " s" }))], onSelect: (v) => cmd("transition", { transition: Number(v) }).catch(failure) });
  const gm = slider({ label: "Master brightness", min: 0, max: 100, value: 100, fmt: (v) => v + "%", onInput: (v) => cmdThrottled("gm", "master", { value: v / 100 }) });
  const bo = h("button", { type: "button", class: "btn danger big-btn", "aria-pressed": "false", style: { width: "160px", height: "56px" }, onclick: () => cmd("blackout").catch(failure) }, "Blackout");
  root.append(h("div", { style: { display: "grid", gridTemplateRows: "1fr auto", minHeight: "100%" } },
    h("div", { class: "vol" },
      h("section", { "aria-label": "Looks" }, h("h1", null, "Looks"), btns.length ? grid : h("p", { class: "muted" }, "No looks are marked for volunteers. An operator can turn that on for a button on the Live screen."), moving.el),
      h("section", { "aria-label": "Run sheet" }, h("h1", null, cl.name), cl.cues.length ? h("ol", { style: { margin: 0, padding: 0 } }, rows) : h("p", { class: "muted" }, "This run sheet has no cues yet."), prompt, go, back),
      h("p", { class: "vol-foot" }, "Lights doing something odd? Press Blackout, then pick a look.")),
    h("div", { class: "vol-bar" }, chips, h("div", { style: { flex: 1, minWidth: "200px" } }, h("div", { class: "small" }, "Master"), gm.el), bo)));
  return {
    update(live) {
      const c = live.cuelists[cl.id];
      const idx = c ? c.index : -1;
      rows.forEach((r, i) => { r.classList.toggle("cur", i === idx); r.lastChild.textContent = i === idx ? "Now" : i === idx + 1 ? "Next" : ""; });
      const nx = cl.cues[idx + 1];
      prompt.textContent = nx ? (nx.trigger.mode === "go" ? `Next: ${nx.name}. Press GO when you are ready.` : `Next: ${nx.name}, starts by itself.`) : "That was the last step.";
      go.disabled = !nx;
      go.textContent = "GO";
      for (const [id, t] of tiles) { const st = live.pbs[id]; const on = !!(st && !st.releasing && st.w > 0.5); t.classList.toggle("active", on); t.setAttribute("aria-pressed", on); }
      moving.update(live);
      chips.set(["0", "0.5", "1", "2", "5"].includes(String(live.tr.transition)) ? String(live.tr.transition) : "");
      gm.set(Math.round(live.master * 100));
      bo.classList.toggle("fill", live.blackout); bo.setAttribute("aria-pressed", live.blackout); bo.textContent = live.blackout ? "Blackout on" : "Blackout";
    },
  };
}
