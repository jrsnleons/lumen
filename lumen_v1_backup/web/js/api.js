// Connection to the Lumen server. One WebSocket carries commands out and state/live updates in.

export const store = { state: null, live: null, dmx: null, conn: "connecting" };
const listeners = { state: new Set(), live: new Set(), conn: new Set(), dmx: new Set() };
let ws = null;
let nextId = 1;
const pending = new Map();
let retry = 500;

export function on(kind, fn) {
  listeners[kind].add(fn);
  return () => listeners[kind].delete(fn);
}
function emit(kind) { for (const fn of listeners[kind]) fn(store[kind === "conn" ? "conn" : kind]); }

export function connect() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  ws = new WebSocket(`${proto}://${location.host}/ws`);
  ws.onopen = () => { retry = 500; setConn("open"); };
  ws.onmessage = (ev) => {
    let m;
    try { m = JSON.parse(ev.data); } catch { return; }
    if (m.t === "state") { store.state = m; emit("state"); }
    else if (m.t === "live") { store.live = m; emit("live"); }
    else if (m.t === "dmx") { store.dmx = m.v; emit("dmx"); }
    else if (m.t === "ack") {
      const p = pending.get(m.id);
      if (p) { pending.delete(m.id); m.ok ? p.resolve(m) : p.reject(new Error(m.error || "That didn't work.")); }
    }
  };
  ws.onclose = () => {
    setConn("closed");
    for (const p of pending.values()) p.reject(new Error("Lost the connection to Lumen."));
    pending.clear();
    setTimeout(connect, retry);
    retry = Math.min(retry * 1.6, 5000);
  };
  ws.onerror = () => ws.close();
}

function setConn(c) { store.conn = c; emit("conn"); }

export function cmd(name, args = {}) {
  return new Promise((resolve, reject) => {
    if (!ws || ws.readyState !== 1) return reject(new Error("Not connected to Lumen yet."));
    const id = nextId++;
    pending.set(id, { resolve, reject });
    ws.send(JSON.stringify({ id, cmd: name, args }));
    setTimeout(() => { if (pending.delete(id)) reject(new Error("Lumen did not answer.")); }, 6000);
  });
}

// Send at most one update per key every `ms` milliseconds (sliders and wheels fire a lot).
const throttles = new Map();
export function cmdThrottled(key, name, args, ms = 50) {
  let t = throttles.get(key);
  if (!t) { t = { timer: null, last: 0, next: null }; throttles.set(key, t); }
  t.next = [name, args];
  const fire = () => {
    t.timer = null; t.last = performance.now();
    const [n, a] = t.next; t.next = null;
    cmd(n, a).catch(() => {});
  };
  if (t.timer) return;
  const wait = Math.max(0, ms - (performance.now() - t.last));
  t.timer = setTimeout(fire, wait);
}

export function cmdQuiet(name, args) { return cmd(name, args).catch(() => {}); }
