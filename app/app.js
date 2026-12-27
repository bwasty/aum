"use strict";
// The aum app's page logic: one file for the Android WebView (assets) and the PWA (iPhone/iPad, served by the
// Workbench at /app/, or the public demo copy). Three ways to reach aum:
//   Android: window.AumNative, the native bridge (MainActivity.java), host from Settings.
//   PWA live: no bridge, the page is served by a Workbench (/app/ over https, i.e. `tailscale serve`, or on
//     http://127.0.0.1): fetch() against the same origin, same contract as the bridge (GET / · POST /command).
//   Demo: anything else (GitHub Pages, file://). Nothing leaves the device.
const $ = id => document.getElementById(id);
const native = window.AumNative || null;           // null in a browser: PWA live mode or demo mode
const sameOrigin = !native && location.pathname.startsWith("/app/")
  && (location.protocol === "https:" || (location.protocol === "http:" && location.hostname === "127.0.0.1"));
const demoSys = { readProc: n => (native && native.readProc ? native.readProc(n) : null) };
let engine = window.AumDemo.create(window.AUM_DEMO_DATA, demoSys);
const pending = {};
let seq = 0, online = false, suggestion = null, from = "v-list";

function show(id) {
  if (id === "v-settings") from = document.querySelector(".view.on").id;
  document.querySelectorAll(".view").forEach(v => v.classList.toggle("on", v.id === id));
  if (id === "v-thread") { $("log").scrollTop = $("log").scrollHeight; }
}
window.aumBack = function () {
  const cur = document.querySelector(".view.on").id;
  if (cur === "v-settings") { show(from === "v-settings" ? "v-list" : from); return true; }
  if (cur === "v-thread") { show("v-list"); return true; }
  return false;
};

// ---- native bridge -------------------------------------------------------
function call(method, ...args) {
  if (sameOrigin) return web[method](...args);
  return new Promise(resolve => {
    const id = "r" + (++seq);
    pending[id] = resolve;
    native[method](id, ...args);
  });
}
window.aumNative = function (id, status, body) {
  const done = pending[id]; delete pending[id];
  if (done) done({ status, body });
};

// ---- same-origin bridge (PWA live mode): the native bridge's contract over fetch -------------------------
// {status, body}: status 0 = unreachable (body = why), probe 200 only for a Workbench, as in MainActivity.
const web = {
  async probe() {
    try {
      const r = await fetch("/", { cache: "no-store", credentials: "omit" });
      const ok = r.status === 200 && (await r.text()).includes(" Workbench</title>");
      return { status: ok ? 200 : 502, body: ok ? "Workbench" : "HTTP " + r.status + ", not a Workbench" };
    } catch (e) { return { status: 0, body: String(e && e.message || e) }; }
  },
  async command(line) {
    try {
      const r = await fetch("/command", { method: "POST", cache: "no-store", credentials: "omit",
        headers: { "Content-Type": "application/json" }, body: JSON.stringify({ line, action: "command" }) });
      return { status: r.status, body: await r.text() };
    } catch (e) { return { status: 0, body: String(e && e.message || e) }; }
  },
};
function hostName() { return sameOrigin ? "this Mac" : native ? native.getHost() : ""; }

// ---- connection ----------------------------------------------------------
function setOnline(on, why) {
  online = on;
  const host = hostName();
  $("badge").textContent = on ? "online" : "demo";
  $("badge").classList.toggle("online", on);
  $("sub").textContent = on ? "online · " + host.replace(/^https?:\/\//, "") : "demo mode (offline)";
  $("status").textContent = on ? "Connected: aum ui answers." : (why ? "Demo mode: " + why : "Demo mode.");
  renderChips();
}
async function connect(announce) {
  if (!sameOrigin && (!native || !native.getHost())) { setOnline(false, native ? "no host set" : "no native bridge"); return; }
  $("status").textContent = "Testing…";
  const r = await call("probe");
  setOnline(r.status === 200, r.status === 200 ? "" : (r.body || "unreachable"));
  if (announce) note(online ? "Connected to " + hostName() : "Host unreachable · demo mode");
}

// ---- thread --------------------------------------------------------------
function note(text) { const d = document.createElement("div"); d.className = "note"; d.textContent = text; add(d); }
function add(el) { $("log").appendChild(el); $("log").scrollTop = $("log").scrollHeight; }
function mine(text, via) {
  const d = document.createElement("div"); d.className = "msg me"; d.textContent = text;
  if (via) { const v = document.createElement("div"); v.className = "via"; v.textContent = via; d.appendChild(v); }
  add(d); $("last").textContent = "You: " + text;
}
function theirs(heading, body) {
  const d = document.createElement("div"); d.className = "msg them";
  if (heading) {
    const h = document.createElement("div");
    h.className = "head " + String(heading).split(" ")[0];
    h.textContent = heading; d.appendChild(h);
  }
  if (body) d.appendChild(document.createTextNode(body));
  add(d); $("last").textContent = heading || body;
}

function setSuggestion(s) {
  suggestion = s && String(s).trim() ? String(s) : null;
  $("line").placeholder = suggestion ? suggestion + "  ⏎" : "Message";
  $("hint").textContent = suggestion ? "Send or . runs " + suggestion + " · long-press the chip to edit" : "";
  renderChips();
}
function renderChips() {
  const box = $("chips"); box.textContent = "";
  const fixed = online ? ["STATUS", "HELP", "MORE"] : ["HELP", "TOP", "MORE", "def DWIM"];
  const list = (suggestion ? [suggestion] : []).concat(fixed.filter(w => w !== suggestion));
  list.forEach((w, i) => {
    const b = document.createElement("button");
    b.type = "button"; b.className = "chip" + (suggestion && i === 0 ? " sugg" : "");
    b.textContent = suggestion && i === 0 ? "⏎ " + w : w;
    b.onclick = () => send(w, suggestion && i === 0 ? "suggestion" : "");
    b.oncontextmenu = e => { e.preventDefault(); $("line").value = w; $("line").focus(); };
    box.appendChild(b);
  });
}

// DWIM: an empty send or a lone "." runs the suggestion on screen.
async function send(text, via) {
  const raw = String(text);
  let line = raw.trim();
  if ((line === "" || line === ".") && suggestion) { via = line === "." ? ". = " + suggestion : "⏎ = suggestion"; line = suggestion; }
  if (line === "") return;
  $("line").value = "";
  mine(line, via);
  if (!online) { demo(raw); return; }
  const r = await call("command", line);
  if (r.status === 0) {
    theirs("FAIL · host", "unreachable: " + r.body + "\nSwitched to demo mode. ⚙ to retry.");
    setOnline(false, "unreachable"); setSuggestion(null); return;
  }
  let data;
  try { data = JSON.parse(r.body); } catch (e) { data = null; }
  if (!data) { theirs("FAIL · HTTP " + r.status, r.body.slice(0, 600)); setSuggestion(null); return; }
  const body = data.message || data.text || data.patch || (data.kind && data.kind !== "text" ? "(" + data.kind + " result: open it in aum ui on the Mac)" : "");
  theirs(data.heading || data.status, body);
  setSuggestion(data.suggestion);
}

// ---- demo mode: the aum CLI's command loop, offline (aum-demo.js; data generated from the CLI) ----
function demo(raw) {
  const r = engine.command(raw);  // Enter/. accept the suggestion inside the engine, as in the CLI
  if (!r) return;
  const [first, ...rest] = r.text.split("\n");
  theirs("DEMO · " + first, rest.join("\n"));
  if (r.code === "EXIT") { engine = window.AumDemo.create(window.AUM_DEMO_DATA, demoSys); return setSuggestion(null); }
  setSuggestion(r.suggestion);
}

// ---- wiring --------------------------------------------------------------
$("composer").addEventListener("submit", e => { e.preventDefault(); send($("line").value); });
$("open-thread").onclick = () => show("v-thread");
$("back").onclick = () => show("v-list");
$("open-settings").onclick = $("open-settings-2").onclick = () => show("v-settings");
$("settings-back").onclick = () => window.aumBack();
$("save").onclick = async () => {
  if (native) native.setHost($("host").value);
  await connect(true);
};
if (native) $("host").value = native.getHost();
if (sameOrigin) {  // PWA live mode: the host is the origin that served this page, not a setting
  $("host").value = "this Mac · " + location.host;
  $("host").readOnly = true;
  $("save").textContent = "Test";
} else if (!native) {  // a public demo copy (e.g. github.io): no host to set here, live mode lives on your own Workbench
  $("host").value = "demo only · live: open /app/ on your Workbench";
  $("host").readOnly = true;
  $("save").hidden = true; if ($("save").style) $("save").style.display = "none";
}
// PWA: offline shell (sw.js). Not in the Android WebView (file://) and harmless where unsupported.
if (!native && "serviceWorker" in navigator && /^https?:$/.test(location.protocol)) {
  navigator.serviceWorker.register("sw.js").catch(() => {});
}
setSuggestion(null);
note("aum · Telegram-style prototype");
connect(false).then(() => { if (!online) setSuggestion("HELP"); });
