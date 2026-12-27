from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('marketplace', '0007_aprobacion')]
    operations = [
        migrations.AddField('item', 'cancelled', models.BooleanField(
            'cancelado por el administrador', default=False,
            help_text='No se borra nada: solo el administrador lo ve.')),
        migrations.AddField('item', 'cancelled_at', models.DateTimeField('cancelado el', null=True, blank=True)),
    ]
