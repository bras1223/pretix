#
# PWA helpers for WWP Check-in (installable web app).
#
from django.http import HttpResponse, JsonResponse
from django.urls import reverse
from django.views import View
from django.templatetags.static import static

from django_scopes import scope

from pretix.base.models import Event


class WebAppManifestView(View):
    """Public manifest so install prompts work even before session cookies settle."""

    def get(self, request, organizer, event):
        index_path = reverse('plugins:wwpcheckin:index', kwargs={
            'organizer': organizer,
            'event': event,
        })
        # Scope must end with / and cover index + SW under this path
        if not index_path.endswith('/'):
            index_path += '/'
        start_url = request.build_absolute_uri(index_path)
        scope_url = start_url
        icon_192 = request.build_absolute_uri(static('pretixbase/img/icons/android-chrome-192x192.png'))
        icon_512 = request.build_absolute_uri(static('pretixbase/img/icons/android-chrome-512x512.png'))
        with scope(organizer=None):
            event_obj = Event.objects.filter(slug=event, organizer__slug=organizer).first()
        event_name = str(event_obj.name) if event_obj else event

        data = {
            'id': f'/wwpcheckin/{organizer}/{event}/',
            'name': f'WWP Check-in – {event_name}',
            'short_name': 'WWP Check-in',
            'description': 'Order-based check-in for pretix',
            'start_url': start_url,
            'scope': scope_url,
            'display': 'standalone',
            'orientation': 'any',
            'background_color': '#ffffff',
            'theme_color': '#3b1c32',
            'icons': [
                {
                    'src': icon_192,
                    'sizes': '192x192',
                    'type': 'image/png',
                    'purpose': 'any',
                },
                {
                    'src': icon_192,
                    'sizes': '192x192',
                    'type': 'image/png',
                    'purpose': 'maskable',
                },
                {
                    'src': icon_512,
                    'sizes': '512x512',
                    'type': 'image/png',
                    'purpose': 'any',
                },
                {
                    'src': icon_512,
                    'sizes': '512x512',
                    'type': 'image/png',
                    'purpose': 'maskable',
                },
            ],
        }
        return JsonResponse(data, content_type='application/manifest+json')


class ServiceWorkerView(View):
    """Minimal service worker required for Chrome installability."""

    def get(self, request, organizer, event):
        index_path = reverse('plugins:wwpcheckin:index', kwargs={
            'organizer': organizer,
            'event': event,
        })
        if not index_path.endswith('/'):
            index_path += '/'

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
        # Allow this SW to control the WWP check-in scope (same directory).
        resp['Service-Worker-Allowed'] = index_path
        resp['Cache-Control'] = 'no-cache'
        return resp
