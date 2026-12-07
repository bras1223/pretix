#
# Caught plugin: auto-add a product on POS orders.
#
from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _

from pretix import __version__ as version


class PosAutoAddApp(AppConfig):
    name = 'pretix.plugins.posautoadd'
    verbose_name = _("POS auto-add product")

    class PretixPluginMeta:
        name = _("POS auto-add product")
        author = _("Caught")
        version = version
        experimental = True
        category = "FEATURE"
        description = _(
            "Automatically add a configured product once to every order created on "
            "selected sales channels (e.g. pretixPOS). Intended so the create-order "
            "API response includes the extra position for clients that re-read it."
        )
        settings_links = [
            ((_("Plugins"), _("POS auto-add")), "plugins:posautoadd:settings", {}),
        ]

    def ready(self):
        from . import signals  # NOQA
