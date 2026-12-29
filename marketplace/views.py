from django.contrib import messages
from django.core.cache import cache
import re
from django.db import transaction
from django.db.models import Case, Count, IntegerField, Max, Q, When
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme, urlencode
from django.views.decorators.http import require_POST

from .forms import ItemForm, MessageForm, ProfileForm
from .middleware import ensure_identity, use_key
from .models import Category, Conversation, Identity, Interest, Item, ItemImage, Message, RetiredKey, new_key, prepare_image

ITEMS = Item.objects.select_related('category').prefetch_related('images')
# Lo que ve el público: solo lo aprobado por el administrador
PUBLIC = ITEMS.filter(approved=True, cancelled=False)
# Disponibles primero, luego solicitados y al final los deshabilitados
STATUS_ORDER = Case(When(status='available', then=0), When(status='requested', then=1),
                    default=2, output_field=IntegerField())


def interested_ids(request):
    if not request.identity:
        return set()
    return set(request.identity.interests.values_list('item_id', flat=True))


def save_images(item, files):
    for f in files:
        ItemImage.objects.create(item=item, image=prepare_image(f))


def is_admin(request):
    u = getattr(request, 'user', None)
    return bool(u and u.is_authenticated and u.is_staff)


def visible_item(request, pk):
    """Artículo sobre el que otras personas pueden actuar (corazón, mensajes): debe estar aprobado."""
    item = get_object_or_404(Item, pk=pk)
    if item.cancelled or (not item.approved and not (request.identity and item.owner_id == request.identity.pk)):
        raise Http404
    return item


def owned_item(request, pk):
    item = get_object_or_404(Item, pk=pk)
    if item.cancelled:
        raise Http404
    if request.identity and item.owner_id == request.identity.pk:
        return item
    return None


def not_owner(request):
    messages.error(request, 'Solo quien publicó puede hacer esto. Si publicaste desde otro '
                            'navegador, entra con tu llave.')
    return redirect('identity')


def normalize_key(raw):
    """Acepta la llave escrita o pegada en cualquier formato: minúsculas, con espacios o sin guiones."""
    k = ''.join(ch for ch in raw.upper() if ch.isalnum())
    return '-'.join(k[i:i + 4] for i in range(0, len(k), 4))


def safe_next(request, value, default):
    if value and url_has_allowed_host_and_scheme(value, allowed_hosts={request.get_host()}):
        return value
    return default


def item_list(request):
    admin_mode = is_admin(request)
    ver = ''
    pending_n = cancelled_n = all_n = 0
    if admin_mode:
        # El administrador ve todo (sin cancelados) por defecto
        ver = request.GET.get('ver') if request.GET.get('ver') in ('pendientes', 'cancelados') else 'todos'
        pending_n = Item.objects.filter(approved=False, cancelled=False).count()
        cancelled_n = Item.objects.filter(cancelled=True).count()
        all_n = Item.objects.filter(cancelled=False).count()
        if ver == 'pendientes':
            items = ITEMS.filter(approved=False, cancelled=False)
        elif ver == 'cancelados':
            items = ITEMS.filter(cancelled=True)
        else:
            items = ITEMS.filter(cancelled=False)
    elif request.identity:
        items = ITEMS.filter(Q(approved=True) | Q(owner=request.identity), cancelled=False)  # el dueño ve sus pendientes
    else:
        items = PUBLIC
    q = request.GET.get('q', '').strip()
    cat = request.GET.get('category', '')
    solo = request.GET.get('solo')
    items = items.order_by(STATUS_ORDER, '-created')
    if solo:
        items = items.filter(status=Item.Status.AVAILABLE)
    if q:
        items = items.filter(Q(title__icontains=q) | Q(description__icontains=q) | Q(area__icontains=q))
    if cat.isdigit():
        items = items.filter(category_id=cat)
    return render(request, 'marketplace/item_list.html', {
        'items': items, 'categories': Category.objects.all(), 'q': q, 'cat': cat,
        'solo': solo, 'interested_ids': interested_ids(request),
        'admin_mode': admin_mode, 'ver': ver, 'pending_n': pending_n, 'cancelled_n': cancelled_n, 'all_n': all_n})


def admin_panel(request):
    """Vista de administrador: resumen, pendientes y usuarios con su llave (solo staff)."""
    if not is_admin(request):
        raise Http404
    users = (Identity.objects
             .annotate(n_items=Count('items', distinct=True),
                       n_pending=Count('items', filter=Q(items__approved=False, items__cancelled=False), distinct=True),
                       n_interests=Count('interests', distinct=True),
                       n_convs=Count('conversations', distinct=True))
             .order_by('-created'))
    return render(request, 'marketplace/admin_panel.html', {
        'users': users,
        'pending': ITEMS.filter(approved=False, cancelled=False).select_related('owner'),
        'cancelled': ITEMS.filter(cancelled=True).select_related('owner'),
        'n_items': Item.objects.count(), 'n_approved': Item.objects.filter(approved=True, cancelled=False).count(),
        'n_disabled': Item.objects.filter(status=Item.Status.DISABLED).count(),
        'n_users': users.count(), 'nueva': request.GET.get('nueva', '')})


@require_POST
def admin_new_key(request):
    """El administrador crea una identidad nueva (nombre + llave) y se la entrega a la persona."""
    if not is_admin(request):
        raise Http404
    name = ' '.join(request.POST.get('name', '').split())[:60]
    if not name:
        messages.error(request, 'Escribe el nombre de la persona para crear su llave.')
        return redirect('admin_panel')
    ident = Identity.objects.create(name=name)
    messages.success(request, f'Llave creada para «{ident.name}». Aparece resaltada abajo.')
    return redirect(f"{reverse('admin_panel')}?nueva={ident.pk}#u{ident.pk}")


@require_POST
def admin_change_key(request, pk):
    """Genera una llave nueva para un usuario existente. La anterior deja de funcionar."""
    if not is_admin(request):
        raise Http404
    ident = get_object_or_404(Identity, pk=pk)
    old = ident.key
    for _ in range(10):  # la colisión es casi imposible, pero la llave es única
        key = new_key()
        if key != old and not Identity.objects.filter(key=key).exists():
            break
    else:
        return JsonResponse({'ok': False, 'error': 'No se pudo generar una llave única.'}, status=500)
    with transaction.atomic():  # la llave vieja queda bloqueada para siempre
        RetiredKey.objects.get_or_create(key=old, defaults={'name': ident.name})
        ident.key = key
        ident.save(update_fields=['key'])
    if request.headers.get('x-requested-with') == 'fetch':
        return JsonResponse({'ok': True, 'key': key, 'name': ident.name})
    messages.success(request, f'Llave de «{ident.name}» cambiada.')
    return redirect(f"{reverse('admin_panel')}?nueva={ident.pk}#u{ident.pk}")


def build_threads(item, me, is_owner):
    """Conversaciones visibles para esta llave: el dueño ve todas las de su artículo,
    cualquier otra llave solo la suya. NO marca nada como leído: eso ocurre al abrir cada conversación."""
    if is_owner:
        convs = (item.conversations.select_related('participant')
                 .annotate(last=Max('messages__created')).order_by('-last'))
    elif me:
        convs = item.conversations.filter(participant=me).select_related('participant')
    else:
        return []
    threads = list(convs)
    for c in threads:
        c.msgs = list(c.messages.select_related('sender'))
        for m in c.msgs:
            m.is_new = m.read_at is None and m.sender_id != me.pk
            m.mine = m.sender_id == me.pk
            m.unseen = m.mine and m.read_at is None and not m.is_system  # la otra persona aún no lo abre
        c.new_count = sum(m.is_new for m in c.msgs)
        c.other = c.participant if is_owner else item.owner
    return threads


def item_detail(request, pk):
    item = get_object_or_404(ITEMS.select_related('owner'), pk=pk)
    me = request.identity
    is_owner = bool(me and item.owner_id == me.pk)
    if not is_admin(request):
        if item.cancelled or (not item.approved and not is_owner):
            raise Http404  # cancelado: solo el administrador; pendiente: su dueño y el administrador
    threads = build_threads(item, me, is_owner)
    waiting = []
    if is_owner:  # interesados con quienes aún no hay conversación
        waiting = (Interest.objects.filter(item=item).exclude(identity__conversations__item=item)
                   .select_related('identity'))
    return render(request, 'marketplace/item_detail.html', {
        'item': item, 'is_owner': is_owner, 'threads': threads, 'waiting': waiting,
        'form': MessageForm(identity=me), 'is_interested': item.pk in interested_ids(request),
        'is_admin': is_admin(request)})


def change_status(item, new):
    """Cambia el estado del artículo si es válido y distinto. Devuelve True si cambió.
    Un artículo deshabilitado ya no se puede reclasificar: solo el administrador (en /admin/)."""
    if item.status == Item.Status.DISABLED:
        return False
    if new in Item.Status.values and new != item.status:
        item.status = new
        item.save(update_fields=['status'])
        return True
    return False


@require_POST
def mark_read(request, pk, cpk):
    """Marca como leídos los mensajes que ESTA llave recibió en una conversación suya."""
    conv = get_object_or_404(Conversation.objects.select_related('item'), pk=cpk, item_id=pk)
    me = request.identity
    if not conv.can_access(me):
        raise Http404
    n = conv.messages.filter(read_at__isnull=True).exclude(sender=me).update(read_at=timezone.now())
    return JsonResponse({'ok': True, 'marked': n})


@require_POST
def send_message(request, pk):
    """Único punto de entrada de mensajes. El acceso lo decide la llave de la cookie:
    el dueño solo escribe en conversaciones de SU artículo; cualquier otra llave, solo en la suya.
    El dueño puede además cambiar el estado del artículo desde el cuadro de respuesta."""
    item = visible_item(request, pk)
    me = request.identity
    if item.status == Item.Status.DISABLED:
        messages.error(request, 'Este artículo está deshabilitado: ya no se pueden enviar mensajes.')
        return redirect(item)
    if me and item.owner_id == me.pk:
        cid, with_id = request.POST.get('conversation', ''), request.POST.get('with', '')
        if cid.isdigit():
            conv = get_object_or_404(Conversation, pk=cid, item=item)
        elif with_id.isdigit():
            other = get_object_or_404(Identity, pk=with_id, interests__item=item)
            conv, _ = Conversation.objects.get_or_create(item=item, participant=other)
        else:
            return redirect(item)
        body = request.POST.get('body', '').strip()[:2000]
        changed = change_status(item, request.POST.get('status', ''))
        if not body and not changed:
            messages.error(request, 'Escribe un mensaje o cambia el estado.')
            return redirect(f'{item.get_absolute_url()}#c{conv.pk}')
        if changed:
            Message.objects.create(conversation=conv, sender=me, is_system=True,
                                   body=f'Estado del artículo: {item.get_status_display()}')
    else:
        form = MessageForm(request.POST, identity=me)
        if not form.is_valid():
            messages.error(request, ' '.join(e for errs in form.errors.values() for e in errs))
            return redirect(item)
        body = form.cleaned_data['body'].strip()
        me = ensure_identity(request, form.cleaned_data.get('name', ''))
        conv, _ = Conversation.objects.get_or_create(item=item, participant=me)
        Interest.objects.get_or_create(identity=me, item=item)  # así lo encuentra en «Me interesan»
    if body:
        Message.objects.create(conversation=conv, sender=request.identity, body=body)
    return redirect(f'{item.get_absolute_url()}#c{conv.pk}')


def item_create(request):
    form = ItemForm(request.POST or None, request.FILES or None, identity=request.identity)
    if request.method == 'POST' and form.is_valid():
        first = request.identity is None
        item = form.save(commit=False)
        item.owner = ensure_identity(request, form.cleaned_data.get('name', ''))
        item.save()
        save_images(item, form.cleaned_data['images'])
        if first:
            return redirect(f"{reverse('identity')}?nuevo={item.pk}")
        messages.success(request, '¡Enviado! Tu artículo queda en revisión: se publicará cuando el administrador lo apruebe.')
        return redirect(item)
    return render(request, 'marketplace/item_form.html', {'form': form, 'title': 'Ofrecer un artículo'})


def item_edit(request, pk):
    item = owned_item(request, pk)
    if item is None:
        return not_owner(request)
    existing = item.images.all()
    form = ItemForm(request.POST or None, request.FILES or None, instance=item,
                    existing=existing.count(), identity=request.identity)
    if request.method == 'POST':
        ids = [int(i) for i in request.POST.getlist('delete_images') if i.isdigit()]
        form.existing = existing.count() - existing.filter(pk__in=ids).count()
        if form.is_valid():
            form.save()
            existing.filter(pk__in=ids).delete()
            save_images(item, form.cleaned_data['images'])
            messages.success(request, 'Cambios guardados.')
            return redirect(item)
    return render(request, 'marketplace/item_form.html',
                  {'form': form, 'title': 'Editar artículo', 'images': existing, 'editing': True})


@require_POST
def item_approve(request, pk):
    """Aprobar desde el sitio: solo el administrador (sesión de /admin/ con is_staff)."""
    if not is_admin(request):
        raise Http404
    item = get_object_or_404(Item, pk=pk)
    item.approved = True
    item.cancelled, item.cancelled_at = False, None
    item.save(update_fields=['approved', 'cancelled', 'cancelled_at'])
    messages.success(request, f'«{item.title}» aprobado: ya aparece en la búsqueda.')
    return redirect(safe_next(request, request.POST.get('next'), item.get_absolute_url()))


@require_POST
def item_cancel(request, pk):
    """Cancelar: no se borra nada; el artículo deja de verlo cualquiera que no sea el administrador."""
    if not is_admin(request):
        raise Http404
    item = get_object_or_404(Item, pk=pk)
    item.cancelled, item.cancelled_at = True, timezone.now()
    item.save(update_fields=['cancelled', 'cancelled_at'])
    messages.success(request, f'«{item.title}» cancelado. Sus datos se conservan; solo tú puedes verlo.')
    return redirect(safe_next(request, request.POST.get('next'), item.get_absolute_url()))


@require_POST
def item_restore(request, pk):
    """Quita la cancelación: vuelve a quedar pendiente de aprobación."""
    if not is_admin(request):
        raise Http404
    item = get_object_or_404(Item, pk=pk)
    item.cancelled, item.cancelled_at, item.approved = False, None, False
    item.save(update_fields=['cancelled', 'cancelled_at', 'approved'])
    messages.success(request, f'«{item.title}» restaurado: quedó pendiente de aprobación.')
    return redirect(safe_next(request, request.POST.get('next'), item.get_absolute_url()))


@require_POST
def item_set_status(request, pk):
    item = owned_item(request, pk)
    if item is None:
        return not_owner(request)
    if item.status == Item.Status.DISABLED:
        messages.error(request, 'Este artículo está deshabilitado. Solo el administrador puede reactivarlo.')
        return redirect(item)
    if change_status(item, request.POST.get('status', '')):
        messages.success(request, f'Estado: {item.get_status_display()}.')
    return redirect(item)


def item_delete(request, pk):
    item = owned_item(request, pk)
    if item is None:
        return not_owner(request)
    if request.method == 'POST':
        item.delete()
        messages.success(request, 'Artículo eliminado.')
        return redirect('offering')
    return render(request, 'marketplace/item_confirm_delete.html', {'item': item})


def offering(request):
    items = ITEMS.filter(owner=request.identity, cancelled=False) if request.identity else []
    return render(request, 'marketplace/offering.html', {'items': items})


def interested(request):
    items = PUBLIC.filter(interests__identity=request.identity) if request.identity else []
    return render(request, 'marketplace/interested.html',
                  {'items': items, 'interested_ids': interested_ids(request)})


@require_POST
def toggle_interest(request, pk):
    item = visible_item(request, pk)
    me = request.identity
    ajax = request.headers.get('x-requested-with') == 'fetch'
    if me and item.owner_id == me.pk:
        if ajax:
            return JsonResponse({'on': False, 'own': True})
        return redirect(item)
    if not (me and me.has_profile):  # primero hay que dejar un nombre
        if ajax:
            return JsonResponse({'need_profile': True})
        return redirect(f"{reverse('profile')}?{urlencode({'next': item.get_absolute_url()})}")
    existing = Interest.objects.filter(identity=me, item=item).first()
    if existing is None and item.status == Item.Status.DISABLED:  # solo se permite quitar, no añadir
        if ajax:
            return JsonResponse({'on': False, 'blocked': True})
        messages.error(request, 'Este artículo está deshabilitado.')
        return redirect(item)
    if existing:
        existing.delete()
        created = False
    else:
        Interest.objects.create(identity=me, item=item)
        created = True
    if ajax:
        return JsonResponse({'on': created})
    return redirect(safe_next(request, request.POST.get('next', ''), item.get_absolute_url()))


def profile(request):
    """Crea la llave (con su nombre) o actualiza el nombre."""
    ajax = request.headers.get('x-requested-with') == 'fetch'
    nxt = safe_next(request, request.POST.get('next') or request.GET.get('next', ''), reverse('identity'))
    if request.identity and request.identity.has_profile:  # el nombre es permanente: solo lo cambia el administrador
        msg = 'Tu nombre no se puede cambiar. Si necesitas corregirlo, escribe al administrador.'
        if request.method == 'POST' and ajax:
            return JsonResponse({'ok': False, 'errors': {'name': [msg]}}, status=403)
        if request.method == 'POST':
            messages.error(request, msg)
        return redirect(nxt)
    form = ProfileForm(request.POST or None, instance=request.identity)
    if request.method == 'POST' and form.is_valid():
        created = request.identity is None
        obj = form.save()
        if created:
            use_key(request, obj)
        if ajax:
            return JsonResponse({'ok': True, 'new_key': created})
        messages.success(request, 'Nombre guardado.' if not created else
                         'Se creó tu llave. Guárdala en «Mi llave».')
        return redirect(nxt)
    if request.method == 'POST' and ajax:
        return JsonResponse({'ok': False, 'errors': {k: [str(e) for e in v] for k, v in form.errors.items()}},
                            status=400)
    return render(request, 'marketplace/profile.html', {'form': form, 'next': nxt})


def identity_page(request):
    """«Mi llave»: ver la llave actual, entrar con otra, o salir de este navegador."""
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'enter':
            found = Identity.objects.filter(key=normalize_key(request.POST.get('key', ''))).first()
            if found:
                use_key(request, found)
                messages.success(request, f'¡Hola, {found.name}! Tus publicaciones están de vuelta.' if found.name
                                 else 'Llave correcta. ¡Tus publicaciones están de vuelta!')
                return redirect('offering')
            messages.error(request, 'Esa llave no existe. Revisa que esté completa.')
        elif action == 'forget':
            request._forget_key = True
            request.identity = None
            messages.success(request, 'Llave olvidada en este navegador.')
        return redirect('identity')
    new_item = None
    nuevo = request.GET.get('nuevo', '')
    if request.identity and nuevo.isdigit():
        new_item = Item.objects.filter(pk=nuevo, owner=request.identity).first()
    me = request.identity
    form = ProfileForm() if me and not me.has_profile else None
    return render(request, 'marketplace/identity.html', {'new_item': new_item, 'form': form})


def too_many_attempts(request):
    """Límite compartido por IP para todo lo que pruebe llaves (30 por minuto)."""
    bucket = f"keylookup:{request.META.get('REMOTE_ADDR', '?')}"
    cache.add(bucket, 0, 60)
    try:
        n = cache.incr(bucket)
    except ValueError:
        cache.set(bucket, 1, 60)
        n = 1
    return n > 30


KEY_RE = re.compile(r'^[A-HJ-NP-Z2-9]{4}(-[A-HJ-NP-Z2-9]{4}){3}$')


@require_POST
def key_restore(request):
    """Recupera la sesión desde el respaldo que el navegador guarda (localStorage / IndexedDB)."""
    if too_many_attempts(request):
        return JsonResponse({'ok': False, 'throttled': True}, status=429)
    ident = Identity.objects.filter(key=normalize_key(request.POST.get('key', ''))).first()
    if ident is None:
        retired = RetiredKey.objects.filter(key=normalize_key(request.POST.get('key', ''))).exists()
        return JsonResponse({'ok': False, 'retired': retired}, status=404)
    use_key(request, ident)
    return JsonResponse({'ok': True, 'name': ident.name})


@require_POST
def key_recreate(request):
    """Vuelve a registrar con su MISMO texto una llave que el navegador conserva pero el servidor perdió."""
    if too_many_attempts(request):
        return JsonResponse({'ok': False, 'throttled': True}, status=429)
    key, name = normalize_key(request.POST.get('key', '')), request.POST.get('name', '').strip()[:60]
    if not KEY_RE.match(key):
        return JsonResponse({'ok': False, 'error': 'Formato de llave no válido.'}, status=400)
    if not name:
        return JsonResponse({'ok': False, 'error': 'Escribe tu nombre.'}, status=400)
    if RetiredKey.objects.filter(key=key).exists():
        return JsonResponse({'ok': False, 'retired': True, 'error': 'El administrador reemplazó esta llave y ya no se puede usar. '
                             'Pídele tu llave nueva y pégala en «Ya tengo una llave».'}, status=403)
    if Identity.objects.filter(key=key).exists():
        return JsonResponse({'ok': False, 'error': 'Esa llave ya existe en el servidor.'}, status=409)
    ident = Identity.objects.create(key=key, name=name)
    use_key(request, ident)
    return JsonResponse({'ok': True, 'name': ident.name})


@require_POST
def key_lookup(request):
    """Al escribir o pegar una llave devuelve el nombre asociado (con límite de intentos por IP)."""
    if too_many_attempts(request):
        return JsonResponse({'found': False, 'throttled': True}, status=429)
    ident = Identity.objects.filter(key=normalize_key(request.POST.get('key', ''))).first()
    retired = ident is None and RetiredKey.objects.filter(key=normalize_key(request.POST.get('key', ''))).exists()
    return JsonResponse({'found': bool(ident), 'name': ident.name if ident else '', 'retired': retired})
