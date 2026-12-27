import json
import shutil
from pathlib import Path

from django.conf import settings
from django.core import serializers
from django.core.management.base import BaseCommand
from django.db import transaction

from marketplace.models import Identity, Item


class Command(BaseCommand):
    help = ('Carga seed_data/ (exportación limpia) UNA sola vez en una base vacía. '
            'Cada usuario recibe una llave nueva y aleatoria: el administrador la ve en la pestaña Admin.')

    def handle(self, *args, **opts):
        src = Path(settings.BASE_DIR) / 'seed_data'
        marker = Path(settings.DATA_DIR) / '.seed_loaded'
        if not (src / 'data.json').exists():
            return self.stdout.write('No hay seed_data/: nada que cargar.')
        if marker.exists() or Item.objects.exists() or Identity.objects.exists():
            return self.stdout.write('La base ya tiene datos (o ya se cargó antes): no se toca.')
        data = (src / 'data.json').read_text(encoding='utf-8')
        with transaction.atomic():
            for obj in serializers.deserialize('json', data):
                if obj.object.__class__.__name__ == 'Category' and type(obj.object).objects.filter(name=obj.object.name).exists():
                    type(obj.object).objects.filter(name=obj.object.name).delete()  # el id del archivo manda
                obj.save()
        n = 0
        for f in (src / 'media').rglob('*'):
            if f.is_file():
                dst = Path(settings.MEDIA_ROOT) / f.relative_to(src / 'media')
                dst.parent.mkdir(parents=True, exist_ok=True)
                if not dst.exists():
                    shutil.copy2(f, dst); n += 1
        Path(settings.DATA_DIR).mkdir(parents=True, exist_ok=True)
        marker.write_text('ok')
        self.stdout.write(self.style.SUCCESS(f'Datos cargados: {Identity.objects.count()} usuarios, '
                                             f'{Item.objects.count()} artículos, {n} fotos.'))
