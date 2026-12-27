from django.db import migrations


def claimed_to_disabled(apps, schema_editor):
    Item = apps.get_model('marketplace', 'Item')
    Item.objects.filter(status='claimed').update(status='disabled')


class Migration(migrations.Migration):
    dependencies = [('marketplace', '0005_estados_y_avisos')]
    operations = [migrations.RunPython(claimed_to_disabled, migrations.RunPython.noop)]
