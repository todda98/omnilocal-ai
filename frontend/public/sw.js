/* OmniLocal AI — Service Worker PWA
 * Strategy:
 *  - navigazioni: network-first con fallback offline alla shell cached;
 *  - asset statici same-origin (/assets/*, shell): cache-first (hash immutabili);
 *  - /api/*, /v1/*, WebSocket e richieste cross-origin: mai intercettate
 *    (il server LLM deve restare live e le risposte non vanno cacheate).
 */
const CACHE = 'omnilocal-shell-v5';
const SHELL = ['/manifest.json', '/favicon.png', '/icons/logo-circle.png', '/icons/icon-192.png', '/icons/icon-512.png'];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE).then((cache) => cache.addAll(SHELL)).then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;

  let url;
  try {
    url = new URL(req.url);
  } catch {
    return;
  }
  if (url.origin !== self.location.origin) return;
  const path = url.pathname;
  if (path.startsWith('/api/') || path.startsWith('/v1/') || path.startsWith('/ws') || path.startsWith('/worldfin')) return;

  if (req.mode === 'navigate' || path === '/' || path === '/index.html') {
    event.respondWith(
      fetch(req, { cache: 'no-store' })
        .then((res) => {
          const copy = res.clone();
          caches.open(CACHE).then((cache) => cache.put('/index.html', copy));
          return res;
        })
        .catch(() => caches.match('/index.html').then((hit) => hit || Response.error()))
    );
    return;
  }

  event.respondWith(
    caches.match(req).then(
      (hit) =>
        hit ||
        fetch(req).then((res) => {
          if (res.ok && (path.startsWith('/assets/') || SHELL.includes(path))) {
            const copy = res.clone();
            caches.open(CACHE).then((cache) => cache.put(req, copy));
          }
          return res;
        })
    )
  );
});