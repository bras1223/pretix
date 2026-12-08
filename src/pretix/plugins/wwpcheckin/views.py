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
from django.conf import settings
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.generic import TemplateView
from django_scopes import scope

from pretix.base.models import Event
from pretix.helpers.countries import CachedCountries
from pretix.helpers.i18n import (
    get_javascript_format, get_javascript_output_format, get_moment_locale,
)


class IndexView(LoginRequiredMixin, TemplateView):
    """
    Standalone WWP Check-in page (outside /control/) so it can be installed as its own PWA.
    """
    template_name = 'pretixplugins/wwpcheckin/index.html'

    def get_login_url(self):
        return reverse('control:auth.login')

    def dispatch(self, request, *args, **kwargs):
        with scope(organizer=None):
            event = Event.objects.filter(
                slug=kwargs['event'],
                organizer__slug=kwargs['organizer'],
            ).select_related('organizer').first()
        if not event:
            raise Http404(_('The selected event was not found or you have no permission to administrate it.'))

        request.event = event
        request.organizer = event.organizer

        with scope(organizer=event.organizer):
            return super().dispatch(request, *args, **kwargs)

    def get(self, request, *args, **kwargs):
        if not request.user.has_event_permission(
            request.organizer,
            request.event,
            ('event.orders:write', 'event.orders:checkin'),
            request=request,
        ):
            raise PermissionDenied(_('You do not have permission to view this content.'))
        return super().get(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        # Control context processor only runs under /control/; provide what the template needs.
        ctx['settings'] = settings
        ctx['html_head'] = ''
        ctx['js_datetime_format'] = get_javascript_format('DATETIME_INPUT_FORMATS')
        ctx['js_date_format'] = get_javascript_format('DATE_INPUT_FORMATS')
        ctx['js_long_date_format'] = get_javascript_output_format('DATE_FORMAT')
        ctx['js_time_format'] = get_javascript_format('TIME_INPUT_FORMATS')
        ctx['js_locale'] = get_moment_locale()
        ctx['countries'] = [
            {
                'key': key,
                'value': name
            }
            for key, name in CachedCountries()
        ]
        return ctx
