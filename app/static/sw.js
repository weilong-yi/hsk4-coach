const CACHE = 'hanzipace-v1';
const SHELL = [
  '/',
  '/style.css',
  '/manifest.webmanifest',
  '/recorder-worklet.js',
  '/js/api.js',
  '/js/app.js',
  '/js/audio.js',
  '/js/conversation.js',
  '/js/graph.js',
  '/js/momentum.js',
  '/js/pinyin.js',
  '/js/placement.js',
  '/js/session.js',
  '/js/speech.js',
  '/js/stats.js',
  '/js/ui.js',
  '/icons/icon-180.png',
  '/icons/icon-192.png',
  '/icons/icon-512.png',
];

self.addEventListener('install', event => {
  event.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', event => {
  event.waitUntil(
    caches.keys()
      .then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', event => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname.startsWith('/api/') || url.pathname === '/tts' || url.pathname.startsWith('/audio/') || url.pathname.startsWith('/fonts/')) {
    return;
  }

  const key = url.pathname === '/' || url.pathname === '/index.html' ? '/' : url.pathname;
  event.respondWith(
    caches.open(CACHE).then(async cache => {
      const hit = await cache.match(key);
      const fresh = fetch(req).then(res => {
        if (res && res.ok && res.type === 'basic') cache.put(key, res.clone());
        return res;
      });
      if (hit) {
        event.waitUntil(fresh.catch(() => {}));
        return hit;
      }
      return fresh;
    })
  );
});
