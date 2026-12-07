#
# Caught plugin: auto-add a product on POS orders.
#
from django import forms
from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from pretix.base.forms import SettingsForm
from pretix.base.models import Event
from pretix.control.views.event import (
    EventSettingsFormView, EventSettingsViewMixin,
)


class PosAutoAddSettingsForm(SettingsForm):
    posautoadd_enabled = forms.BooleanField(
        label=_('Enable POS auto-add'),
        help_text=_(
            'When enabled, the selected product is added once (at €0) to every new order '
            'on the configured sales channels. The order create API response is refreshed '
            'after this, so online clients may see the extra position. pretixPOS may or '
            'may not print it depending on whether it uses that response.'
        ),
        required=False,
    )
    posautoadd_sales_channels = forms.CharField(
        label=_('Sales channel identifiers'),
        help_text=_('Comma-separated channel identifiers, e.g. pos'),
        required=False,
        initial='pos',
    )
    posautoadd_item_id = forms.ChoiceField(
        label=_('Product to auto-add'),
        help_text=_(
            'Must be a product without variations, with a quota, preferably €0. '
            'Assign a badge/ticket layout to this product if you want it printed.'
        ),
        required=False,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        items = self.obj.items.filter(active=True).order_by('name')
        choices = [('', '---------')]
        for item in items:
            label = str(item.name)
            if item.has_variations:
                label = f'{label} (has variations — not supported)'
            choices.append((str(item.pk), label))
        self.fields['posautoadd_item_id'].choices = choices


class PosAutoAddSettings(EventSettingsViewMixin, EventSettingsFormView):
    model = Event
    form_class = PosAutoAddSettingsForm
    template_name = 'pretixplugins/posautoadd/settings.html'
    permission = 'event.settings.general:write'

    def get_success_url(self) -> str:
        return reverse('plugins:posautoadd:settings', kwargs={
            'organizer': self.request.event.organizer.slug,
            'event': self.request.event.slug,
        })
