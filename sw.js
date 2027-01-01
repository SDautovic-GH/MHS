const CACHE_NAME = 'mhs-sports-v4';
const SHELL_ASSETS = [
  './',
  './volleyball',
  './guide',
  './manifest.json',
  './icon-192.png',
  './icon-512.png'
];

// Strip `redirected: true` so Chromium/Edge never throw ERR_FAILED when serving
// a cached response for a navigation request (e.g. Cloudflare Pages 308 pretty URLs).
async function cleanResponse(res) {
  if (!res.redirected) return res;
  const body = await res.arrayBuffer();
  return new Response(body, {
    status: res.status,
    statusText: res.statusText,
    headers: new Headers(res.headers)
  });
}

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then(async (cache) => {
        await Promise.allSettled(
          SHELL_ASSETS.map(async (asset) => {
            const res = await fetch(asset, { cache: 'reload' });
            if (res.ok && !res.redirected) {
              await cache.put(asset, res);
            }
          })
        );
      })
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(
        keys.filter((key) => key !== CACHE_NAME).map((key) => caches.delete(key))
      ))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;

  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  // Navigation requests (HTML pages): network-first, never return a redirected response.
  if (req.mode === 'navigate') {
    event.respondWith(
      fetch(req)
        .then(async (res) => {
          const safeRes = await cleanResponse(res);
          if (safeRes.ok) {
            const copy = safeRes.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(req, copy));
          }
          return safeRes;
        })
        .catch(async () => {
          const cached = await caches.match(req);
          if (cached) return cleanResponse(cached);
          const cleanPath = url.pathname.replace(/\.html$/, '') || '/';
          const alt = await caches.match(cleanPath);
          if (alt) return cleanResponse(alt);
          return caches.match('./');
        })
    );
    return;
  }

  // Network-first for live schedule/score/stats/archive JSON so data stays fresh online and works offline.
  if (url.pathname.endsWith('.json')) {
    event.respondWith(
      fetch(req)
        .then((res) => {
          if (res.ok && !res.redirected) {
            const copy = res.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(req, copy));
          }
          return res;
        })
        .catch(() => caches.match(req))
    );
    return;
  }

  // Stale-while-revalidate for static assets (icons, manifest).
  event.respondWith(
    caches.match(req).then((cached) => {
      const networkFetch = fetch(req)
        .then((res) => {
          if (res.ok && !res.redirected) {
            const copy = res.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(req, copy));
          }
          return res;
        })
        .catch(() => cached);
      return cached || networkFetch;
    })
  );
});

self.addEventListener('push', (event) => {
  let payload = {
    title: 'MHS Sports',
    body: 'Schedule or score update available.',
    url: './',
    tag: 'mhs-sports-update',
    icon: './icon-192.png'
  };

  if (event.data) {
    try {
      const parsed = event.data.json();
      payload = { ...payload, ...parsed };
    } catch (e) {
      payload.body = event.data.text() || payload.body;
    }
  }

  event.waitUntil(
    self.registration.showNotification(payload.title, {
      body: payload.body,
      icon: payload.icon,
      badge: './icon-192.png',
      tag: payload.tag,
      data: { url: payload.url || './' }
    })
  );
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const targetUrl = (event.notification.data && event.notification.data.url) || './';

  event.waitUntil(
    clients.matchAll({ type: 'window', includeUncontrolled: true }).then((windowClients) => {
      for (const client of windowClients) {
        if ('focus' in client) {
          client.navigate(targetUrl).catch(() => {});
          return client.focus();
        }
      }
      if (clients.openWindow) {
        return clients.openWindow(targetUrl);
      }
    })
  );
});
