// Offline cache for the aum PWA. Bump VERSION when files change.
const VERSION = "aum-app-1";
const FILES = ["./", "index.html", "aum-demo.js", "aum-demo-data.js", "manifest.webmanifest", "icon-180.png", "icon-192.png", "icon-512.png"];
self.addEventListener("install", e => e.waitUntil(caches.open(VERSION).then(c => c.addAll(FILES)).then(() => self.skipWaiting())));
self.addEventListener("activate", e => e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== VERSION).map(k => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener("fetch", e => {
  const u = new URL(e.request.url);
  if (u.origin !== location.origin) return;            // host (aum ui) requests go straight to the network
  e.respondWith(caches.match(e.request).then(r => r || fetch(e.request)));
});
