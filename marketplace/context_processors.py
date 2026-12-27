from django.db.models import Count, Q

from .models import Message


def share(request):
    from django.conf import settings
    return {'share_base': getattr(settings, 'SHARE_BASE_URL', '').rstrip('/')}


def unread(request):
    me = getattr(request, 'identity', None)
    if not me:
        return {'unread_by_item': {}, 'unread_total': 0, 'unread_first': None}
    rows = (Message.objects.filter(read_at__isnull=True, conversation__item__cancelled=False).exclude(sender=me)
            .filter(Q(conversation__item__owner=me) | Q(conversation__participant=me))
            .values('conversation__item_id').annotate(n=Count('id')).order_by('-n'))
    by_item = {r['conversation__item_id']: r['n'] for r in rows}
    return {'unread_by_item': by_item, 'unread_total': sum(by_item.values()),
            'unread_first': next(iter(by_item), None)}
