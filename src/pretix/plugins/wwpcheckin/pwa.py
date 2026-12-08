#
# PWA helpers for WWP Check-in (installable web app).
#
from django.http import HttpResponse, JsonResponse
from django.urls import reverse
from django.views import View
from django.templatetags.static import static


class WebAppManifestView(View):
    """Public manifest so install prompts work even before session cookies settle."""

    def get(self, request, organizer, event):
        index_path = reverse('plugins:wwpcheckin:index', kwargs={
            'organizer': organizer,
            'event': event,
        })
        start_url = request.build_absolute_uri(index_path)
        icon_192 = request.build_absolute_uri(static('pretixbase/img/icons/android-chrome-192x192.png'))
        icon_512 = request.build_absolute_uri(static('pretixbase/img/icons/android-chrome-512x512.png'))
        event_name = str(getattr(request, 'event', None).name) if getattr(request, 'event', None) else event

        data = {
            'id': start_url,
            'name': f'WWP Check-in – {event_name}',
            'short_name': 'WWP Check-in',
            'description': 'Order-based check-in for pretix',
            'start_url': start_url,
            'scope': start_url,
            'display': 'standalone',
            'orientation': 'any',
            'background_color': '#ffffff',
            'theme_color': '#3b1c32',
            'icons': [
                {
                    'src': icon_192,
                    'sizes': '192x192',
                    'type': 'image/png',
                    'purpose': 'any maskable',
                },
                {
                    'src': icon_512,
                    'sizes': '512x512',
                    'type': 'image/png',
                    'purpose': 'any maskable',
                },
            ],
        }
        return JsonResponse(data, content_type='application/manifest+json')


class ServiceWorkerView(View):
    """Minimal service worker required for Chrome installability."""

    def get(self, request, organizer, event):
        # Keep network-first; only needed so the page is installable as a PWA.
        body = """
self.addEventListener('install', (event) => {
  self.skipWaiting();
});
self.addEventListener('activate', (event) => {
  event.waitUntil(self.clients.claim());
});
self.addEventListener('fetch', (event) => {
  event.respondWith(fetch(event.request));
});
""".strip()
        resp = HttpResponse(body, content_type='application/javascript; charset=utf-8')
        resp['Service-Worker-Allowed'] = reverse('plugins:wwpcheckin:index', kwargs={
            'organizer': organizer,
            'event': event,
        })
        resp['Cache-Control'] = 'no-cache'
        return resp
