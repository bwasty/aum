// Service worker for the aum PWA: served from /app/ by the Workbench (live mode) or from the public demo copy.
// It handles only GETs of the app's own files inside its scope: network first (a fresh page whenever the Mac
// answers), the cached copy when offline or after 4 s. Everything else, POST /command and the GET / probe
// included, never reaches respondWith: straight to the network, never cached. Bump VERSION when FILES change.
const VERSION = "aum-app-3";
const FILES = ["./", "index.html", "app.js", "aum-demo.js", "aum-demo-data.js",
               "manifest.webmanifest", "icon-180.png", "icon-192.png", "icon-512.png"];
const SHELL = new Set(FILES.map(f => new URL(f, self.registration.scope).href));

self.addEventListener("install", e => e.waitUntil(
  caches.open(VERSION).then(c => c.addAll(FILES)).then(() => self.skipWaiting())));
self.addEventListener("activate", e => e.waitUntil(
  caches.keys().then(ks => Promise.all(ks.filter(k => k !== VERSION).map(k => caches.delete(k))))
    .then(() => self.clients.claim())));

self.addEventListener("fetch", e => {
  const req = e.request, u = new URL(req.url);
  if (req.method !== "GET" || !SHELL.has(u.origin + u.pathname)) return;  // network only, not cached
  const net = fetch(req).then(res => {
    if (res.ok) { const copy = res.clone(); caches.open(VERSION).then(c => c.put(req, copy)); }
    return res;
  });
  const cached = () => caches.match(req, { ignoreSearch: true });
  const slow = new Promise(resolve => setTimeout(resolve, 4000)).then(cached);
  e.respondWith(Promise.race([net.catch(cached), slow.then(r => r || net)]).then(r => r || net));
});
