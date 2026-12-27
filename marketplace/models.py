import secrets
from io import BytesIO
from uuid import uuid4

from django.core.files.base import ContentFile
from django.db import models
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.urls import reverse
from PIL import Image, ImageOps

ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'  # sin 0/O/1/I para evitar confusiones


def new_key():
    raw = ''.join(secrets.choice(ALPHABET) for _ in range(16))
    return '-'.join(raw[i:i + 4] for i in range(0, 16, 4))


class Identity(models.Model):
    """Identidad anónima: la llave vive en una cookie del navegador."""
    key = models.CharField('llave', max_length=19, unique=True, default=new_key, editable=False)
    name = models.CharField('nombre', max_length=60, blank=True)
    created = models.DateTimeField('creada', auto_now_add=True)

    class Meta:
        verbose_name = 'identidad'
        verbose_name_plural = 'identidades'

    def __str__(self):
        return f'{self.name or "(sin nombre)"} · {self.key[:4]}-…'

    @property
    def has_profile(self):
        return bool(self.name)


class RetiredKey(models.Model):
    """Llaves que el administrador reemplazó. Quedan bloqueadas: nadie puede volver a registrarlas."""
    key = models.CharField('llave retirada', max_length=19, unique=True)
    name = models.CharField('nombre de quien la tenía', max_length=60, blank=True)
    retired = models.DateTimeField('retirada', auto_now_add=True)

    class Meta:
        verbose_name = 'llave retirada'
        verbose_name_plural = 'llaves retiradas'

    def __str__(self):
        return f'{self.key[:4]}-… ({self.name})'


class Category(models.Model):
    name = models.CharField('nombre', max_length=60, unique=True)

    class Meta:
        verbose_name = 'categoría'
        verbose_name_plural = 'categorías'
        ordering = ['name']

    def __str__(self):
        return self.name


class Item(models.Model):
    class Condition(models.TextChoices):
        NEW = 'new', 'Como nuevo'
        GOOD = 'good', 'Bueno'
        FAIR = 'fair', 'Regular'
        PARTS = 'parts', 'Para piezas o reparar'

    class Status(models.TextChoices):
        AVAILABLE = 'available', 'Disponible'
        REQUESTED = 'requested', 'Solicitado'
        DISABLED = 'disabled', 'Deshabilitado'

    owner = models.ForeignKey(Identity, on_delete=models.CASCADE, related_name='items')
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name='items', verbose_name='categoría')
    title = models.CharField('título', max_length=120)
    description = models.TextField('descripción')
    condition = models.CharField('condición', max_length=10, choices=Condition.choices, default=Condition.GOOD)
    area = models.CharField('zona de recogida', max_length=80,
                            help_text='Ej.: Brandon, South Tampa, Westchase')
    status = models.CharField('estado', max_length=10, choices=Status.choices, default=Status.AVAILABLE)
    approved = models.BooleanField('aprobado por el administrador', default=False,
                                   help_text='Hasta que no se apruebe, solo quien lo publicó puede verlo.')
    cancelled = models.BooleanField('cancelado por el administrador', default=False,
                                    help_text='No se borra nada: solo el administrador lo ve.')
    cancelled_at = models.DateTimeField('cancelado el', null=True, blank=True)
    created = models.DateTimeField('publicado', auto_now_add=True)

    class Meta:
        verbose_name = 'artículo'
        verbose_name_plural = 'artículos'
        ordering = ['-created']

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse('item_detail', args=[self.pk])

    @property
    def is_live(self):
        """Visible al público: aprobado y no cancelado."""
        return self.approved and not self.cancelled

    @property
    def cover(self):
        imgs = list(self.images.all())
        return imgs[0] if imgs else None


def prepare_image(upload, max_side=1600):
    """Corrige la rotación EXIF, reduce el tamaño y guarda como JPEG."""
    img = ImageOps.exif_transpose(Image.open(upload))
    if img.mode in ('RGBA', 'LA', 'P'):
        img = img.convert('RGBA')
        bg = Image.new('RGB', img.size, 'white')
        bg.paste(img, mask=img.split()[-1])
        img = bg
    elif img.mode != 'RGB':
        img = img.convert('RGB')
    img.thumbnail((max_side, max_side))
    buf = BytesIO()
    img.save(buf, 'JPEG', quality=85, optimize=True)
    return ContentFile(buf.getvalue(), name=f'{uuid4().hex}.jpg')


class ItemImage(models.Model):
    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name='images')
    image = models.ImageField('foto', upload_to='items/%Y/%m/')

    class Meta:
        ordering = ['id']
        verbose_name = 'foto'
        verbose_name_plural = 'fotos'


@receiver(post_delete, sender=ItemImage)
def _delete_file(sender, instance, **kwargs):
    if instance.image:
        instance.image.delete(save=False)


class Conversation(models.Model):
    """Conversación privada entre el dueño del artículo y otra llave. Solo se ve desde el artículo."""
    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name='conversations')
    participant = models.ForeignKey(Identity, on_delete=models.CASCADE, related_name='conversations')
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'conversación'
        verbose_name_plural = 'conversaciones'
        constraints = [models.UniqueConstraint(fields=['item', 'participant'], name='unique_conversation')]

    def __str__(self):
        return f'Conversación #{self.pk}'

    def can_access(self, identity):
        return bool(identity) and identity.pk in (self.participant_id, self.item.owner_id)


class Message(models.Model):
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name='messages')
    sender = models.ForeignKey(Identity, on_delete=models.CASCADE, related_name='sent_messages')
    body = models.TextField('mensaje', max_length=2000)
    created = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)
    is_system = models.BooleanField('aviso del sistema', default=False)

    class Meta:
        verbose_name = 'mensaje'
        verbose_name_plural = 'mensajes'
        ordering = ['created', 'id']


class Interest(models.Model):
    identity = models.ForeignKey(Identity, on_delete=models.CASCADE, related_name='interests')
    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name='interests')
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'interés'
        verbose_name_plural = 'intereses'
        ordering = ['-created']
        constraints = [models.UniqueConstraint(fields=['identity', 'item'], name='unique_interest')]




