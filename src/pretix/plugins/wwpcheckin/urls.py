#
# This file is part of pretix (Community Edition).
#
# Copyright (C) 2014-2020  Raphael Michel and contributors
# Copyright (C) 2020-today pretix GmbH and contributors
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU Affero General
# Public License as published by the Free Software Foundation in version 3 of the License.
#
# ADDITIONAL TERMS APPLY: Pursuant to Section 7 of the GNU Affero General Public License, additional terms are
# applicable granting you additional permissions and placing additional restrictions on your usage of this software.
# Please refer to the pretix LICENSE file to obtain the full terms applicable to this work. If you did not receive
# this file, see <https://pretix.eu/about/en/license>.
#
# This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied
# warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU Affero General Public License for more
# details.
#
# You should have received a copy of the GNU Affero General Public License along with this program.  If not, see
# <https://www.gnu.org/licenses/>.
#
from django.contrib.auth import logout as auth_logout
from django.http import HttpResponse
from django.shortcuts import redirect
from django.urls import re_path, reverse
from django.views.generic import RedirectView
from django_scopes import scopes_disabled

from pretix.base.models import CheckinList, User
from pretix.helpers.security import session_login

from .pwa import ServiceWorkerView, WebAppManifestView
from .views import IndexView


def token_login_redirect(request, token):
    try:
        if not token:
            return HttpResponse("Token is required.", status=400)

        user = User.objects.get(auth_token=token)

        with scopes_disabled():
            checkin_list = None
            if user.checkinlist_id not in (None, ''):
                try:
                    checkin_list = CheckinList.objects.select_related(
                        'event', 'event__organizer'
                    ).get(pk=int(user.checkinlist_id))
                except (ValueError, TypeError, CheckinList.DoesNotExist):
                    checkin_list = None

        if not checkin_list:
            return HttpResponse("No check-in list configured for this user.", status=403)

        auth_logout(request)
        session_login(request, user, keep_logged_in=True)
        request.session.set_expiry(14 * 24 * 60 * 60)
        target = reverse('plugins:wwpcheckin:index', kwargs={
            'organizer': checkin_list.event.organizer.slug,
            'event': checkin_list.event.slug,
        })
        return redirect(f'{target}#{checkin_list.pk}')
    except User.DoesNotExist:
        return HttpResponse("Invalid token.", status=401)


urlpatterns = [
    re_path(r'^wwp/(?P<token>[a-zA-Z0-9\-]+)/$',
            token_login_redirect, name='token_login'),
    # Standalone installable app (outside /control so it is not swallowed by the control PWA)
    re_path(r'^wwpcheckin/(?P<organizer>[^/]+)/(?P<event>[^/]+)/$',
            IndexView.as_view(), name='index'),
    re_path(r'^wwpcheckin/(?P<organizer>[^/]+)/(?P<event>[^/]+)/manifest\.webmanifest$',
            WebAppManifestView.as_view(), name='manifest'),
    re_path(r'^wwpcheckin/(?P<organizer>[^/]+)/(?P<event>[^/]+)/sw\.js$',
            ServiceWorkerView.as_view(), name='serviceworker'),
    # Legacy control URL → standalone app
    re_path(
        r'^control/event/(?P<organizer>[^/]+)/(?P<event>[^/]+)/wwpcheckin/$',
        RedirectView.as_view(pattern_name='plugins:wwpcheckin:index', permanent=False, query_string=True),
        name='index_legacy',
    ),
]
