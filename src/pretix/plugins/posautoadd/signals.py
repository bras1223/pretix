#
# Caught plugin: auto-add a product on POS orders.
#
import logging
from decimal import Decimal

from django.dispatch import receiver
from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from pretix.base.models import Item
from pretix.base.services.orders import OrderChangeManager, OrderError
from pretix.base.signals import logentry_display, order_placed
from pretix.control.signals import nav_event_settings

logger = logging.getLogger(__name__)


@receiver(nav_event_settings, dispatch_uid='posautoadd_nav')
def navbar_settings(sender, request, **kwargs):
    url = request.resolver_match
    if not request.user.has_event_permission(
        request.organizer, request.event, 'event.settings.general:write', request=request
    ):
        return []
    return [{
        'label': _('POS auto-add'),
        'url': reverse('plugins:posautoadd:settings', kwargs={
            'event': request.event.slug,
            'organizer': request.organizer.slug,
        }),
        'active': url.namespace == 'plugins:posautoadd',
    }]


@receiver(logentry_display, dispatch_uid='posautoadd_logentry_display')
def posautoadd_logentry_display(sender, logentry, **kwargs):
    plains = {
        'pretix.plugins.posautoadd.position_added': _('POS auto-add product was added to the order.'),
        'pretix.plugins.posautoadd.failed': _('POS auto-add product could not be added.'),
    }
    if logentry.action_type in plains:
        return plains[logentry.action_type]


@receiver(order_placed, dispatch_uid='posautoadd_order_placed')
def auto_add_on_order_placed(sender, order, **kwargs):
    if not sender.settings.get('posautoadd_enabled', as_type=bool):
        return

    channels = sender.settings.get('posautoadd_sales_channels', as_type=str) or 'pos'
    allowed = {c.strip() for c in channels.split(',') if c.strip()}
    if order.sales_channel.identifier not in allowed:
        return

    raw_item_id = sender.settings.get('posautoadd_item_id', as_type=str) or ''
    if not str(raw_item_id).strip():
        return
    try:
        item_id = int(raw_item_id)
    except (TypeError, ValueError):
        logger.warning('posautoadd: invalid item id %r on event %s', raw_item_id, sender.slug)
        return

    if order.positions.filter(item_id=item_id).exists():
        return

    try:
        item = sender.items.get(pk=item_id, active=True)
    except Item.DoesNotExist:
        logger.warning('posautoadd: item %s missing/inactive on event %s', item_id, sender.slug)
        return

    if item.has_variations:
        logger.warning('posautoadd: item %s has variations; skipping', item_id)
        return

    first = order.positions.order_by('positionid').first()
    subevent = first.subevent if first else None
    if sender.has_subevents and not subevent:
        logger.warning('posautoadd: order %s has no subevent; skipping', order.code)
        return

    try:
        ocm = OrderChangeManager(
            order,
            notify=False,
            reissue_invoice=False,
        )
        ocm.add_position(
            item=item,
            variation=None,
            price=Decimal('0.00'),
            subevent=subevent,
        )
        ocm.commit()
        order.log_action(
            'pretix.plugins.posautoadd.position_added',
            data={
                'item': item.pk,
                'item_name': str(item.name),
            },
        )
    except OrderError as e:
        logger.warning('posautoadd: failed for order %s: %s', order.code, e)
        order.log_action(
            'pretix.plugins.posautoadd.failed',
            data={'error': str(e), 'item': item_id},
        )
    except Exception:
        logger.exception('posautoadd: unexpected error for order %s', order.code)
