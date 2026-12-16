// Only the generic error page lives in the worker. Never store or replay user data.
const offline = {{ offline|tojson }};
self.addEventListener('activate', event => event.waitUntil(self.clients.claim()));
self.addEventListener('fetch', event => {
  const request = event.request;
  if (request.method !== 'GET' || request.mode !== 'navigate') return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin || !['/', '/admin', '/statistiken', '/profiles', '/unlock', '/admin/tools'].includes(url.pathname)) return;
  const unavailable = () => new Response(offline, {
    status: 503,
    headers: {'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store'}
  });
  event.respondWith(fetch(request).then(response =>
    [502, 503, 504].includes(response.status) ? unavailable() : response
  ).catch(unavailable));
});
