from django.contrib import admin
from django.utils.safestring import mark_safe

from .models import Category, Identity, Interest, Item, ItemImage, RetiredKey


class ImageInline(admin.TabularInline):
    model = ItemImage
    extra = 0


class ApprovalFilter(admin.SimpleListFilter):
    """Filtro especial: artículos pendientes de aprobación."""
    title = 'aprobación'
    parameter_name = 'aprobacion'

    def lookups(self, request, model_admin):
        pend = Item.objects.filter(approved=False, cancelled=False).count()
        canc = Item.objects.filter(cancelled=True).count()
        return [('pendientes', f'🔍 Pendientes de aprobar ({pend})'), ('aprobados', '✔ Aprobados'),
                ('cancelados', f'⛔ Cancelados ({canc})')]

    def queryset(self, request, queryset):
        if self.value() == 'pendientes':
            return queryset.filter(approved=False, cancelled=False)
        if self.value() == 'aprobados':
            return queryset.filter(approved=True, cancelled=False)
        if self.value() == 'cancelados':
            return queryset.filter(cancelled=True)


@admin.register(Item)
class ItemAdmin(admin.ModelAdmin):
    list_display = ('title', 'aprobacion', 'category', 'area', 'status', 'created')
    list_filter = (ApprovalFilter, 'status', 'category', 'condition')
    search_fields = ('title', 'description', 'area')
    inlines = [ImageInline]
    actions = ['approve', 'cancel', 'reactivate']

    @admin.display(description='Aprobación', ordering='approved')
    def aprobacion(self, obj):
        if obj.cancelled:
            return mark_safe('<b style="color:#b3261e">⛔ Cancelado</b>')
        if obj.approved:
            return mark_safe('<span style="color:#2e8b57">✔ Aprobado</span>')
        return mark_safe('<b style="color:#b36b00">🔍 Pendiente</b>')

    @admin.action(description='✔ Aprobar publicación (permitir que se publique)')
    def approve(self, request, queryset):
        n = queryset.filter(approved=False).update(approved=True, cancelled=False, cancelled_at=None)
        self.message_user(request, f'{n} artículo(s) aprobado(s) y publicado(s).')

    @admin.action(description='⛔ Cancelar (se conserva, solo el administrador lo ve)')
    def cancel(self, request, queryset):
        from django.utils import timezone
        n = queryset.filter(cancelled=False).update(cancelled=True, cancelled_at=timezone.now())
        self.message_user(request, f'{n} artículo(s) cancelado(s).')

    @admin.action(description='Reactivar (marcar como Disponible)')
    def reactivate(self, request, queryset):
        n = queryset.update(status=Item.Status.AVAILABLE)
        self.message_user(request, f'{n} artículo(s) reactivado(s).')

    def response_change(self, request, obj):
        if '_approve' in request.POST:
            obj.approved = True
            obj.save(update_fields=['approved'])
            self.message_user(request, f'«{obj.title}» aprobado: ya aparece en la búsqueda.')
        return super().response_change(request, obj)


@admin.register(Identity)
class IdentityAdmin(admin.ModelAdmin):
    """La llave NO se muestra: quien la ve puede actuar como esa persona.
    El nombre es permanente para los usuarios: solo se corrige desde aquí."""
    list_display = ('name', 'created')
    fields = ('name', 'created')
    readonly_fields = ('created',)
    search_fields = ('name',)


_django_login = admin.site.login


def _login_to_panel(request, extra_context=None):
    """Tras iniciar sesión el administrador va a la vista principal (salvo que venga con un destino propio
    distinto del índice de Django admin)."""
    extra = dict(extra_context or {})
    if request.GET.get('next') in (None, '/admin/') and request.POST.get('next') in (None, '/admin/'):
        extra['next'] = '/'
    response = _django_login(request, extra_context=extra)
    if request.method == 'POST' and response.status_code == 302 and response['Location'] == '/admin/':
        response['Location'] = '/'
    return response


admin.site.login = _login_to_panel

_django_logout = admin.site.logout


def _logout_to_main(request, extra_context=None):
    """Al cerrar sesión el administrador vuelve a la vista principal."""
    response = _django_logout(request, extra_context=extra_context)
    if request.method == 'POST':
        from django.shortcuts import redirect
        return redirect('/')
    return response


admin.site.logout = _logout_to_main

admin.site.register(Category)
admin.site.register(Interest)


@admin.register(RetiredKey)
class RetiredKeyAdmin(admin.ModelAdmin):
    """Solo lectura: las llaves reemplazadas no se pueden volver a registrar."""
    list_display = ('name', 'retired')
    fields = ('name', 'retired')
    readonly_fields = ('name', 'retired')
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False

# Las conversaciones (Conversation / Message) no se registran a propósito: son privadas.
