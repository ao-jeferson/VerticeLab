// Service worker do VerticeLab: recebe notificações Web Push e mostra no sistema.
self.addEventListener('install', (event) => self.skipWaiting());
self.addEventListener('activate', (event) => event.waitUntil(self.clients.claim()));

self.addEventListener('push', (event) => {
  let data = { title: 'VerticeLab', body: 'Nova notificação.' };
  try {
    data = { ...data, ...event.data.json() };
  } catch {
    // Sem JSON: mantém o texto padrão.
  }
  event.waitUntil(self.registration.showNotification(data.title, { body: data.body, tag: 'verticelab', icon: '/icon-192.png' }));
});
