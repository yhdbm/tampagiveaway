from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('marketplace', '0008_cancelado')]
    operations = [
        migrations.CreateModel(
            name='RetiredKey',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('key', models.CharField(max_length=19, unique=True, verbose_name='llave retirada')),
                ('name', models.CharField(blank=True, max_length=60, verbose_name='nombre de quien la tenía')),
                ('retired', models.DateTimeField(auto_now_add=True, verbose_name='retirada')),
            ],
            options={'verbose_name': 'llave retirada', 'verbose_name_plural': 'llaves retiradas'},
        ),
    ]
