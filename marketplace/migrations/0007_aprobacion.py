from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('marketplace', '0006_claimed_a_deshabilitado')]
    operations = [
        # Todo lo que ya estaba publicado queda aprobado; lo nuevo nace pendiente.
        migrations.AddField('item', 'approved', models.BooleanField('aprobado', default=True)),
        migrations.AlterField('item', 'approved', models.BooleanField(
            'aprobado por el administrador', default=False,
            help_text='Hasta que no se apruebe, solo quien lo publicó puede verlo.')),
    ]
