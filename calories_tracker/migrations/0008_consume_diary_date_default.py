from django.db import migrations, models
from django.utils import timezone


class Migration(migrations.Migration):
    dependencies = [('calories_tracker', '0007_usda_starter_catalog')]

    operations = [
        # Both settings are Python-side defaults on the same non-null date column.
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AlterField(
                    model_name='consume',
                    name='date',
                    field=models.DateField(default=timezone.localdate),
                ),
            ],
        ),
    ]
