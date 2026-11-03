// Connection to the Lumen server: one WebSocket for commands and live data, HTTP as a fallback.
export const store = { state: null, live: null, dmx: null, conn: "connecting", role: "volunteer", token: null };
const subs = new Set();
const pending = new Map();
let ws = null, nextId = 1, retry = 500;

const TOKEN_KEY = "lumen.token";
const read = (k) => { try { return localStorage.getItem(k); } catch { return null; } };
const write = (k, v) => { try { v == null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch { /* storage blocked */ } };

export function subscribe(fn) { subs.add(fn); return () => subs.delete(fn); }
function emit(kind) { for (const fn of [...subs]) { try { fn(kind); } catch (e) { console.error(e); } } }

export function connect() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  ws = new WebSocket(`${proto}://${location.host}/ws`);
  ws.onopen = () => {
    store.conn = "open"; retry = 500;
    const token = read(TOKEN_KEY);
    if (token) cmd("hello", { token }).then((r) => { store.role = r.role; emit("role"); }).catch(() => {});
    emit("conn");
  };
  ws.onmessage = (ev) => {
    const m = JSON.parse(ev.data);
    if (m.t === "state") { store.state = m; emit("state"); }
    else if (m.t === "live") { store.live = m; emit("live"); }
    else if (m.t === "dmx") { store.dmx = Uint8Array.from(atob(m.v), (c) => c.charCodeAt(0)); emit("dmx"); }
    else if (m.t === "ack") {
      if (m.role && m.role !== store.role) { store.role = m.role; emit("role"); }
      const p = pending.get(m.rid);
      if (p) { pending.delete(m.rid); m.ok ? p.resolve(m) : p.reject(new Error(m.error || "That did not work.")); }
    }
  };
  ws.onclose = () => {
    store.conn = "lost"; emit("conn");
    for (const p of pending.values()) p.reject(new Error("Lost connection to Lumen."));
    pending.clear();
    setTimeout(connect, retry); retry = Math.min(retry * 2, 5000);
  };
}

export function cmd(name, args = {}) {
  if (!ws || ws.readyState !== 1) return Promise.reject(new Error("Not connected to Lumen yet."));
  const id = nextId++;
  return new Promise((resolve, reject) => {
    pending.set(id, { resolve, reject });
    ws.send(JSON.stringify({ cmd: name, args, id }));
  });
}

const timers = new Map();
/** Fast drags: send at most one command per key every 50 ms, always ending on the last value. */
export function cmdThrottled(key, name, args) {
  const t = timers.get(key) || { last: 0, timer: null };
  timers.set(key, t);
  t.args = args;
  const run = () => { t.last = performance.now(); t.timer = null; cmd(name, t.args).catch((e) => toastError(e)); };
  if (t.timer) return;
  const wait = Math.max(0, 50 - (performance.now() - t.last));
  t.timer = setTimeout(run, wait);
}

let toastError = () => {};
export function onError(fn) { toastError = fn; }

export function setToken(t) { store.token = t; write(TOKEN_KEY, t); }
export function dmxSubscribe(on) { return cmd("dmx.subscribe", { on }).catch(() => {}); }
