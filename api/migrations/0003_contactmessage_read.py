from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('api', '0002_contactmessage_sent_at')]

    operations = [
        migrations.AddField(
            model_name='contactmessage',
            name='read',
            field=models.BooleanField(default=False),
        ),
    ]
