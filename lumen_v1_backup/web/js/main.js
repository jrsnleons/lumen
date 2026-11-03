import { store, on, connect, cmd } from "./api.js";
import { h, failure } from "./ui.js";

const routes = {
  home: () => import("./views/home.js"),
  looks: () => import("./views/looks.js"),
  effects: () => import("./views/effects.js"),
  run: () => import("./views/runsheet.js"),
  setup: () => import("./views/setup.js"),
};
const titles = { home: "Home", looks: "Looks", effects: "Effects", run: "Run sheet", setup: "Setup" };

const root = document.getElementById("view");
const banner = document.getElementById("banner");
const barBlackout = document.getElementById("bar-blackout");
let current = null;     // { name, view }
let routeToken = 0;

function routeName() {
  const n = (location.hash.replace(/^#\/?/, "") || "home").split("/")[0];
  return routes[n] ? n : "home";
}

function loading(text) {
  root.replaceChildren(h("div", { class: "loading" }, h("h2", null, text)));
}

async function show() {
  const name = routeName();
  const token = ++routeToken;
  for (const a of document.querySelectorAll("[data-route]")) {
    if (a.dataset.route === name) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  }
  document.title = `${titles[name]} · Lumen`;
  barBlackout.hidden = name === "home";
  if (current && current.view.destroy) current.view.destroy();
  current = null;
  if (!store.state) { loading(store.conn === "closed" ? "Can't reach Lumen" : "Connecting to Lumen"); return; }
  let mod;
  try { mod = await routes[name](); } catch (e) { loading("This screen failed to load"); console.error(e); return; }
  if (token !== routeToken) return;
  root.replaceChildren();
  const view = mod.mount(root);
  current = { name, view };
  if (view.onState) view.onState(store.state);
  if (store.live && view.onLive) view.onLive(store.live);
  root.focus({ preventScroll: true });
}

// Rebuilding a view while someone is typing in it would eat their input, so wait until they leave the field.
let pendingState = false;
on("state", (s) => {
  if (!current) { show(); return; }
  const active = document.activeElement;
  if (active && root.contains(active) && /^(INPUT|SELECT|TEXTAREA)$/.test(active.tagName) && active.type !== "range") {
    if (!pendingState) {
      pendingState = true;
      active.addEventListener("blur", () => { pendingState = false; if (current && current.view.onState) current.view.onState(store.state); }, { once: true });
    }
    return;
  }
  if (current.view.onState) current.view.onState(s);
});

on("live", (l) => {
  if (current && current.view.onLive) current.view.onLive(l);
  barBlackout.setAttribute("aria-pressed", String(l.blackout));
  barBlackout.textContent = l.blackout ? "Lights are off" : "Blackout";
  paintBanner();
});
on("conn", () => { paintBanner(); if (!current) show(); });

function paintBanner() {
  const out = store.live && store.live.output;
  let html = null;
  if (store.conn === "closed") html = ["Lost the connection to Lumen.", " Reconnecting. The lights keep doing what they were doing."];
  else if (out && out.mode === "hardware" && !out.connected) html = [out.message, null];
  else if (out && out.mode === "sim") html = ["Practice mode.", " Nothing is sent to the lights. Switch to real lights in Setup."];
  if (!html) { banner.hidden = true; return; }
  banner.hidden = false;
  banner.replaceChildren(h("strong", null, html[0]), html[1] || "");
}

barBlackout.addEventListener("click", () => cmd("blackout", {}).catch(failure));
window.addEventListener("hashchange", show);

connect();
show();
