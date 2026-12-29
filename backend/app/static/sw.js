/* Vellora Service Worker：仅缓存应用外壳（页面与静态资源），接口 /api/* 永远走网络，不缓存业务数据。
 * 策略：网络优先（保证升级后刷新即是新版本），断网时回退到缓存外壳。
 */
const CACHE = 'vellora-shell-v1';
const SHELL = [
  '/',
  '/static/styles.css',
  '/static/app.js',
  '/static/favicon.png',
  '/static/brand/vellora-logo-light.png',
  '/static/icons/icon-192.png',
  '/manifest.webmanifest'
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches
      .open(CACHE)
      .then((cache) => cache.addAll(SHELL))
      .catch(() => undefined)
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((key) => key !== CACHE).map((key) => caches.delete(key))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const request = event.request;
  if (request.method !== 'GET') return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname.startsWith('/api/')) return; // 接口不缓存
  if (url.pathname === '/sw.js') return;

  event.respondWith(
    fetch(request)
      .then((response) => {
        if (response && response.ok) {
          const copy = response.clone();
          caches.open(CACHE).then((cache) => cache.put(request, copy)).catch(() => undefined);
        }
        return response;
      })
      .catch(() =>
        caches.match(request).then((hit) => hit || (request.mode === 'navigate' ? caches.match('/') : Response.error()))
      )
  );
});
