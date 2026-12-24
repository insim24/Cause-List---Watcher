// Service worker for the dashboard: shows push notifications and opens the
// dashboard when one is tapped. It deliberately has no 'fetch' handler, so it
// never caches or serves an old copy of the page.
//
// Push payload (JSON): {"title": "...", "body": "...", "tag": "..."}
// `tag` is optional; a later notification with the same tag replaces the
// earlier one instead of stacking up.

const DASHBOARD = 'causelist_dashboard.html';

self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (event) => event.waitUntil(self.clients.claim()));

function readPayload(data) {
  if (!data) return {};
  try {
    const parsed = data.json();
    return parsed && typeof parsed === 'object' ? parsed : { body: String(parsed) };
  } catch (e) {
    return { body: data.text() };   // not JSON: show it as plain text
  }
}

self.addEventListener('push', (event) => {
  const p = readPayload(event.data);
  const options = {
    body: p.body || '',
    icon: 'icon-192.png',
    badge: 'icon-192.png',
    vibrate: [200, 100, 200],   // Android only; iOS uses its own alert settings
  };
  if (p.tag) options.tag = p.tag;
  // Always show something: browsers revoke a subscription whose pushes are silent.
  event.waitUntil(self.registration.showNotification(p.title || 'Causelist', options));
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const url = new URL(DASHBOARD, self.registration.scope).href;
  event.waitUntil((async () => {
    const tabs = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
    const open = tabs.find((c) => c.url.split(/[?#]/)[0] === url);
    if (open) {
      try { return await open.focus(); } catch (e) { /* not focusable: open a new one */ }
    }
    return self.clients.openWindow(url);
  })());
});
