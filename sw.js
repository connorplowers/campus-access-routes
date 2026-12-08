/* Service worker: keeps HWS GPS working with weak or no service.
   - The app itself (page, campus data, icons, map libraries) is saved on install.
   - App files: try the network first (so updates arrive), fall back to the saved copy after 4 s.
   - Map tiles, styles and fonts: show the saved copy straight away and refresh it in the background.
   Bump VERSION when the list of app files changes. */
const VERSION = "hws-gps-v2";   // v2: new app logo
const APP_CACHE = `${VERSION}-app`;
const MAP_CACHE = `${VERSION}-map`;
const MAP_LIMIT = 2500;   // map tile entries kept

const APP_FILES = [
  "./", "index.html", "manifest.webmanifest", "data/campus-graph.js",
  "icons/icon-192.png", "icons/icon-512.png", "icons/apple-touch-icon.png", "icons/favicon-32.png",
];
const LIBRARIES = [
  "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.css",
  "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.js",
  "https://cdnjs.cloudflare.com/ajax/libs/maplibre-gl/4.7.1/maplibre-gl.css",
  "https://cdnjs.cloudflare.com/ajax/libs/maplibre-gl/4.7.1/maplibre-gl.js",
  "https://unpkg.com/@maplibre/maplibre-gl-leaflet@0.0.22/leaflet-maplibre-gl.js",
];
const LIBRARY_HOSTS = ["cdnjs.cloudflare.com", "unpkg.com"];
const MAP_HOSTS = ["tiles.openfreemap.org", "tile.openstreetmap.org"];

self.addEventListener("install", event => {
  event.waitUntil((async () => {
    const cache = await caches.open(APP_CACHE);
    await cache.addAll(APP_FILES);
    // Libraries are loaded by plain <script> tags, so save them the same way (no-cors).
    await Promise.all(LIBRARIES.map(async url => {
      try { await cache.put(url, await fetch(url, { mode: "no-cors" })); } catch (e) { /* saved next time */ }
    }));
    await self.skipWaiting();
  })());
});

self.addEventListener("activate", event => {
  event.waitUntil((async () => {
    for (const key of await caches.keys()) if (!key.startsWith(VERSION)) await caches.delete(key);
    await self.clients.claim();
  })());
});

self.addEventListener("fetch", event => {
  const req = event.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.searchParams.has("ping")) return;                       // connection checks always go to the network
  if (url.origin === self.location.origin) return event.respondWith(networkFirst(req));
  if (LIBRARY_HOSTS.includes(url.hostname)) return event.respondWith(cacheFirst(req, APP_CACHE));
  if (MAP_HOSTS.includes(url.hostname)) return event.respondWith(staleWhileRevalidate(event, req));
});

async function networkFirst(req) {
  const cache = await caches.open(APP_CACHE);
  const network = fetch(req).then(res => {
    if (res.ok) cache.put(req, res.clone());
    return res;
  });
  network.catch(() => {});                                        // handled below; avoid "uncaught" noise
  const saved = cache.match(req, { ignoreSearch: req.mode === "navigate" })
    .then(r => r || (req.mode === "navigate" ? cache.match("./") : undefined));
  try {
    // Give the network 4 seconds; with weak service, use the saved copy instead.
    return await Promise.race([network, new Promise((_, reject) => setTimeout(() => reject(new Error("slow")), 4000))]);
  } catch (e) {
    const r = await saved;
    if (r) return r;
    return network;   // nothing saved yet: keep waiting for the network
  }
}

async function cacheFirst(req, cacheName) {
  const cache = await caches.open(cacheName);
  const hit = await cache.match(req);
  if (hit) return hit;
  const res = await fetch(req);
  if (res.ok || res.type === "opaque") cache.put(req, res.clone());
  return res;
}

async function staleWhileRevalidate(event, req) {
  const cache = await caches.open(MAP_CACHE);
  const hit = await cache.match(req);
  const update = fetch(req).then(res => {
    if (res.ok) { cache.put(req, res.clone()); trim(cache); }
    return res;
  }).catch(() => hit || Response.error());
  if (hit) { event.waitUntil(update); return hit; }
  return update;
}

let trimming = false;
async function trim(cache) {
  if (trimming) return;
  trimming = true;
  try {
    const keys = await cache.keys();
    for (let i = 0; i < keys.length - MAP_LIMIT; i++) await cache.delete(keys[i]);
  } finally { trimming = false; }
}
