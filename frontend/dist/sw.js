// Service worker do VerticeLab, gerado no build por vite.config.js com
// a versão e a lista de assets reais daquela build.
// Shell e assets com hash em cache para abrir instalado e offline;
// /api nunca é cacheada: dado do homelab velho fingindo ser fresco, não.
const VERSION = '6cbc899afd17';
const PRECACHE = [
  "/",
  "/index.html",
  "/manifest.webmanifest",
  "/icon-192.png",
  "/icon-512.png",
  "/icon-maskable-512.png",
  "/apple-touch-icon.png",
  "/assets/addon-fit-YJmn1quW.js",
  "/assets/geist-latin-ext-wght-normal-uV_q8Aq_.woff2",
  "/assets/geist-latin-wght-normal-BQdwXu15.woff2",
  "/assets/index-CbI7CqLc.js",
  "/assets/index-Cf_Ywge8.css",
  "/assets/xterm-BT7tBf8A.js"
];
const CACHE = `verticelab-${VERSION}`;

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE).then((cache) => cache.addAll(PRECACHE)),
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => k.startsWith('verticelab-') && k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

// Nova versão espera o toque em Atualizar no painel (lib/pwa.js).
self.addEventListener('message', (event) => {
  if (event.data?.type === 'SKIP_WAITING') self.skipWaiting();
  // O painel pergunta a versão antes de mostrar o banner: dispensada, ela não volta.
  if (event.data?.type === 'GET_VERSION') event.ports?.[0]?.postMessage({ version: VERSION });
});

self.addEventListener('fetch', (event) => {
  const { request } = event;
  if (request.method !== 'GET') return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  // API: sempre rede. Offline, erro JSON claro em vez de dado velho.
  if (url.pathname.startsWith('/api/')) {
    event.respondWith(
      fetch(request).catch(
        () =>
          new Response(JSON.stringify({ detail: 'Sem conexão com o painel.', offline: true }), {
            status: 503,
            headers: { 'Content-Type': 'application/json' },
          }),
      ),
    );
    return;
  }

  // Navegação: rede primeiro (versão nova entra), shell do cache offline.
  if (request.mode === 'navigate') {
    event.respondWith(
      fetch(request).catch(async () => {
        const cache = await caches.open(CACHE);
        return (await cache.match('/index.html')) || (await cache.match('/'));
      }),
    );
    return;
  }

  // Assets com hash e ícones: cache primeiro, rede completa o que faltar.
  event.respondWith(
    caches.match(request).then(
      (hit) =>
        hit ||
        fetch(request).then((response) => {
          if (response.ok) {
            const copy = response.clone();
            caches.open(CACHE).then((cache) => cache.put(request, copy));
          }
          return response;
        }),
    ),
  );
});

// Web Push (comportamento anterior, preservado).
self.addEventListener('push', (event) => {
  let data = { title: 'VerticeLab', body: 'Nova notificação.' };
  try {
    data = { ...data, ...event.data.json() };
  } catch {
    // Sem JSON: mantém o texto padrão.
  }
  event.waitUntil(self.registration.showNotification(data.title, { body: data.body, tag: 'verticelab', icon: '/icon-192.png' }));
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  event.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((clients) => {
      const open = clients.find((c) => new URL(c.url).origin === self.location.origin);
      return open ? open.focus() : self.clients.openWindow('/');
    }),
  );
});
