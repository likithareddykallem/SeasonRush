// Season Rush service worker.
// 1. Web Share Target: WhatsApp "Share" POSTs the voice note / photo / text to /share-target.
//    We park it in a cache and redirect to the app, which picks it up and starts the ingest.
// 2. Keeps the app shell cached so it opens on a weak connection.
const SHARE_CACHE = "sr-share";
const SHELL_CACHE = "sr-shell-v1";

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => e.waitUntil(self.clients.claim()));

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (event.request.method === "POST" && url.pathname === "/share-target") {
    event.respondWith(receiveShare(event.request));
    return;
  }
  if (event.request.method !== "GET" || url.origin !== self.location.origin) return;
  // Only app files: with hosting=lambda the API shares this origin, and orders must not be cached.
  const appFile = event.request.mode === "navigate" || url.pathname.startsWith("/assets/") || /\.(js|json|svg|png|webmanifest)$/.test(url.pathname);
  if (!appFile) return;
  // Network first, cache as fallback (app shell + built assets).
  event.respondWith(
    fetch(event.request)
      .then((res) => {
        if (res.ok) {
          const copy = res.clone();
          caches.open(SHELL_CACHE).then((c) => c.put(event.request, copy));
        }
        return res;
      })
      .catch(() => caches.match(event.request).then((r) => r || caches.match("/"))),
  );
});

async function receiveShare(request) {
  const form = await request.formData();
  const cache = await caches.open(SHARE_CACHE);
  await Promise.all((await cache.keys()).map((k) => cache.delete(k)));
  const file = form.getAll("media").find((f) => f && typeof f !== "string" && f.size > 0);
  if (file) {
    await cache.put(
      "/shared/file",
      new Response(file, {
        headers: { "content-type": file.type || "application/octet-stream", "x-filename": encodeURIComponent(file.name || "shared") },
      }),
    );
  }
  const text = [form.get("title"), form.get("text"), form.get("url")].filter(Boolean).join("\n").trim();
  if (text) await cache.put("/shared/text", new Response(text));
  return Response.redirect("/?shared=1", 303);
}
