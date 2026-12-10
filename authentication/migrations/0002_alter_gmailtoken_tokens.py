from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("authentication", "0001_initial"),
    ]

    operations = [
        migrations.AlterField(
            model_name="gmailtoken",
            name="access_token",
            field=models.TextField(),
        ),
        migrations.AlterField(
            model_name="gmailtoken",
            name="refresh_token",
            field=models.TextField(blank=True, null=True),
        ),
        migrations.AlterField(
            model_name="gmailtoken",
            name="client_id",
            field=models.CharField(blank=True, max_length=300, null=True),
        ),
        migrations.AlterField(
            model_name="gmailtoken",
            name="client_secret",
            field=models.CharField(blank=True, max_length=300, null=True),
        ),
    ]
