// Service worker: permite instalar la web como app y abrirla sin conexión con lo último que se vio.
// Siempre intenta primero internet (así ves siempre la última versión publicada) y solo si no hay
// conexión usa la copia guardada. Los precios, APIs y librerías de otras webs no se guardan.
const CACHE = 'mi-panel-v2';
const CORE = ['./', './manifest.webmanifest', './icons/icon-192.png', './icons/icon-512.png', './icons/icon.svg'];

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(CORE)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys()
    .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener('fetch', (e) => {
  const req = e.request;
  if (req.method !== 'GET' || new URL(req.url).origin !== self.location.origin) return;   // lo de otras webs: directo
  // La página siempre se comprueba con el servidor (sin esperar a que caduque la caché del navegador),
  // para que la app instalada muestre al abrirla la última versión publicada.
  const net = req.mode === 'navigate' ? fetch(req.url, { cache: 'no-cache', credentials: 'same-origin' }) : fetch(req);
  e.respondWith(
    net
      .then((res) => {
        if (res.ok) { const copy = res.clone(); caches.open(CACHE).then((c) => c.put(req, copy)); }
        return res;
      })
      .catch(() => caches.match(req, { ignoreSearch: true })
        .then((r) => r || (req.mode === 'navigate' ? caches.match('./') : undefined)))
  );
});

// Al tocar un aviso de alineación: abre (o trae al frente) el panel y va a la tarjeta del activo
self.addEventListener('notificationclick', (e) => {
  e.notification.close();
  const card = e.notification.data && e.notification.data.card;
  e.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((list) => {
    const c = list.find((x) => x.url.startsWith(self.registration.scope));
    if (c) { c.postMessage({ card }); return c.focus(); }
    return self.clients.openWindow(self.registration.scope + (card ? '#card-' + card : ''));
  }));
});
