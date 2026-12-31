import django.utils.timezone
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('quiz', '0001_initial')]

    operations = [
        migrations.AddField(
            model_name='quiztaker',
            name='created_at',
            field=models.DateTimeField(null=True, editable=False),
        ),
        migrations.AlterField(
            model_name='quiztaker',
            name='created_at',
            field=models.DateTimeField(default=django.utils.timezone.now, null=True, editable=False),
        ),
    ]

