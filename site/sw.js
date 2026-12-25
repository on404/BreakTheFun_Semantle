// Offline support. Pages and data: network first (always the newest word), cached copy when
// offline. Fonts and icons: cache first (they never change).
const CACHE = "btf-dev";   // the site build names it after a hash of the files
const SHELL = ["./", "index.html", "stats.html", "calc.html", "llm.html", "style.css", "common.js", "explain.js", "calc.js", "calc.css", "stats.css", "llm.js", "llm.css", "fonts/fonts.css",
               "manifest.webmanifest", "icons/icon-192.png"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});
self.addEventListener("fetch", (e) => {
  const req = e.request;
  if (req.method !== "GET" || new URL(req.url).origin !== location.origin) return;
  const stable = /\/(fonts|icons|model)\//.test(req.url);  // the word model only changes with a new cache name
  if (stable) {
    e.respondWith(caches.match(req).then((hit) => hit || fetch(req).then((res) => {
      const copy = res.clone(); caches.open(CACHE).then((c) => c.put(req, copy)); return res;
    })));
    return;
  }
  e.respondWith(fetch(req).then((res) => {
    if (res.ok) { const copy = res.clone(); caches.open(CACHE).then((c) => c.put(req, copy)); }
    return res;
  }).catch(() => caches.match(req, { ignoreSearch: true })));
});
