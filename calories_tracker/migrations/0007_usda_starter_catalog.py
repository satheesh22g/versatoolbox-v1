import json
from pathlib import Path

from django.db import migrations


def add_usda_starter(apps, schema_editor):
    Food = apps.get_model('calories_tracker', 'Food')
    rows = Food.objects.using(schema_editor.connection.alias)
    data = json.loads(Path(__file__).with_name('usda_starter.json').read_text(encoding='utf-8'))
    for item in data:
        source = item.pop('source')
        rows.get_or_create(source=source, owner=None, defaults=item)


class Migration(migrations.Migration):
    dependencies = [('calories_tracker', '0006_nutritiontarget_waterentry_and_more')]
    # Keep food references on reverse so recorded meals do not lose their source.
    operations = [migrations.RunPython(add_usda_starter, migrations.RunPython.noop)]
