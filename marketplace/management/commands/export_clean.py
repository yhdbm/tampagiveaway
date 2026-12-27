import json
import shutil
from pathlib import Path

from django.conf import settings
from django.core import serializers
from django.core.management.base import BaseCommand

from marketplace.models import Category, Identity, Item, ItemImage


class Command(BaseCommand):
    help = ('Exporta una copia LIMPIA a seed_data/: categorías, usuarios (solo nombre, SIN llave), artículos y fotos. '
            'No incluye llaves, mensajes, conversaciones, corazones, usuarios administradores ni artículos cancelados.')

    def handle(self, *args, **opts):
        out = Path(settings.BASE_DIR) / 'seed_data'
        objs = []
        for qs in (Category.objects.all(), Identity.objects.all(), Item.objects.filter(cancelled=False),
                   ItemImage.objects.filter(item__cancelled=False)):
            objs += json.loads(serializers.serialize('json', qs))
        for o in objs:
            o['fields'].pop('key', None)  # la llave NUNCA se exporta: se genera nueva al cargar
        if out.exists():
            shutil.rmtree(out)
        (out / 'media').mkdir(parents=True)
        n = 0
        for im in ItemImage.objects.filter(item__cancelled=False):
            src = Path(settings.MEDIA_ROOT) / im.image.name
            if src.exists():
                dst = out / 'media' / im.image.name
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
                n += 1
        (out / 'data.json').write_text(json.dumps(objs, ensure_ascii=False, indent=1), encoding='utf-8')
        self.stdout.write(self.style.SUCCESS(f'{len(objs)} registros y {n} fotos exportados a {out}'))
