/* Bathinda 360 service worker.
 * - App shell and hashed build assets are cached so the app opens fast and works on poor connections.
 * - Signed-in API responses (complaints, notifications, personal data) are NEVER cached: they always go to the network.
 * - Public, non-personal API data (/api/v1/public/*: city updates, helplines, transparency figures) is network-first
 *   with a cached fallback, so the Info Center still shows the last known updates when offline.
 */
const VERSION = "b360-v1";
const SHELL = `${VERSION}-shell`;
const RUNTIME = `${VERSION}-runtime`;
const PUBLIC_API = `${VERSION}-public-api`;
const PRECACHE = ["/", "/offline.html", "/manifest.webmanifest", "/favicon.svg", "/icons/icon-192.png", "/icons/icon-512.png"];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(SHELL).then((c) => c.addAll(PRECACHE)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => !k.startsWith(VERSION)).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

async function networkFirst(request, cacheName, fallbackUrl) {
  const cache = await caches.open(cacheName);
  try {
    const res = await fetch(request);
    if (res.ok) cache.put(fallbackUrl ?? request, res.clone());
    return res;
  } catch (err) {
    const hit = await cache.match(fallbackUrl ?? request);
    if (hit) return hit;
    throw err;
  }
}

async function cacheFirst(request) {
  const cache = await caches.open(RUNTIME);
  const hit = await cache.match(request);
  if (hit) return hit;
  const res = await fetch(request);
  if (res.ok) cache.put(request, res.clone());
  return res;
}

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return; // map tiles etc.: browser default

  if (url.pathname.startsWith("/api/")) {
    if (url.pathname.startsWith("/api/v1/public/") && !req.headers.get("Authorization")) {
      event.respondWith(networkFirst(req, PUBLIC_API));
    }
    return; // everything else under /api: network only, never cached
  }

  if (req.mode === "navigate") {
    // Single-page app: any route is served by the shell. Offline → last shell, else the offline page.
    event.respondWith(
      networkFirst(req, SHELL, "/").catch(async () => (await caches.match("/offline.html")) ?? Response.error()),
    );
    return;
  }

  if (url.pathname.startsWith("/assets/") || url.pathname.startsWith("/icons/")) {
    event.respondWith(cacheFirst(req));
  }
});
