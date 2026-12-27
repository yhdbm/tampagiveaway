from django.core.management.base import BaseCommand
from marketplace.models import Category

NAMES = ['Muebles', 'Electrónicos', 'Ropa', 'Niños y bebés', 'Hogar y cocina', 'Libros y películas',
         'Herramientas y jardín', 'Deportes y aire libre', 'Juguetes y juegos', 'Otros']


class Command(BaseCommand):
    help = 'Crea las categorías por defecto'

    def handle(self, *args, **opts):
        for n in NAMES:
            Category.objects.get_or_create(name=n)
        self.stdout.write(self.style.SUCCESS('Categorías listas.'))
