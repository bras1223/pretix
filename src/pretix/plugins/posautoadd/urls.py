#
# Caught plugin: auto-add a product on POS orders.
#
from django.urls import re_path

from .views import PosAutoAddSettings

urlpatterns = [
    re_path(
        r'^control/event/(?P<organizer>[^/]+)/(?P<event>[^/]+)/posautoadd/settings$',
        PosAutoAddSettings.as_view(),
        name='settings',
    ),
]
