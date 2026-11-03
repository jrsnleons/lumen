// Boot: connect, pick the workspace for the current role, build the shared frame, route key and live events.
import { connect, subscribe, store, cmd } from "./api.js";
import { h, failure, emptyState } from "./ui.js";
import { S, L, isOperator } from "./data.js";
import { buildToolbar, buildGroups, buildExecBar, WORKSPACES, setTheme } from "./shell.js";
import { bindKeys, ctx } from "./keys.js";

const VIEWS = {
  quick: ["./views/quick.js", "quick"], live: ["./views/live.js", "full"], program: ["./views/program.js", "full"], effects: ["./views/effects.js", "full"],
  cues: ["./views/cues.js", "wide"], faders: ["./views/faders.js", "wide"], follow: ["./views/follow.js", "wide"], setup: ["./views/setup.js", "setup"], run: ["./views/volunteer.js", "volunteer"],
};
const $app = document.getElementById("app"), $tb = document.getElementById("toolbar"), $gr = document.getElementById("groups"), $work = document.getElementById("work"), $ex = document.getElementById("execbar");
const banner = document.getElementById("banner");
let route = null, view = null, tbUpdate = () => {}, grUpdate = () => {}, exUpdate = () => {}, building = 0;

try { setTheme(localStorage.getItem("lumen.theme") || "dark"); } catch { setTheme("dark"); }

function pick() {
  let r = (location.hash.replace(/^#\/?/, "") || (() => { try { return localStorage.getItem("lumen.route"); } catch { return null; } })() || "quick");
  if (!isOperator()) r = r === "run" ? "run" : "quick";
  else if (r === "run" || !VIEWS[r]) r = "quick";
  return r;
}
function go(r) { location.hash = "#/" + r; }
ctx.go = go;
ctx.remount = () => render();

async function render() {
  if (!store.state) return;
  const mine = ++building;
  const focus = document.activeElement && document.activeElement.dataset ? document.activeElement.dataset.fid : null;
  const scroll = $work.scrollTop;
  route = pick();
  ctx.route = route;
  const [path, chrome] = VIEWS[route];
  $app.dataset.chrome = chrome;
  try { localStorage.setItem("lumen.route", route); } catch { /* storage blocked */ }
  if (view && view.destroy) view.destroy();
  tbUpdate = buildToolbar($tb, route, go);
  if (chrome === "full") grUpdate = buildGroups($gr); else $gr.replaceChildren();
  if (chrome === "full" || chrome === "wide") exUpdate = buildExecBar($ex); else $ex.replaceChildren();
  $work.replaceChildren();
  const mod = await import(path);
  if (mine !== building) return;
  view = mod.mount($work, ctx);
  paintLive();
  bindKeys();
  $work.scrollTop = scroll;
  if (focus) { const el = $work.querySelector(`[data-fid="${focus}"]`); if (el) el.focus(); }
}
function paintLive() {
  const live = L();
  if (!live) return;
  tbUpdate(live); grUpdate(live); exUpdate(live);
  view && view.update && view.update(live);
}

subscribe((kind) => {
  if (kind === "state") {
    if (store.state.settings.theme && !localStorage.getItem("lumen.theme")) setTheme(store.state.settings.theme);
    render();
  } else if (kind === "live") paintLive();
  else if (kind === "role") { if (!isOperator() && route !== "quick" && route !== "run") location.hash = "#/quick"; render(); }
  else if (kind === "conn") {
    banner.hidden = store.conn === "open";
    banner.textContent = store.conn === "connecting" ? "Connecting to the lighting Mac…" : "Lost connection to Lumen. The lights keep their last state. Reconnecting.";
  } else if (kind === "dmx" && view && view.dmx) view.dmx(store.dmx);
});
window.addEventListener("hashchange", () => { if (store.state && pick() !== route) render(); });

$work.append(emptyState("Connecting to the lighting Mac…", "Lumen opens as soon as the server answers."));
connect();
