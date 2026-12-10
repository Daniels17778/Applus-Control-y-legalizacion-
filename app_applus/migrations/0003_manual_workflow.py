from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("app_applus", "0002_factura")]

    operations = [
        migrations.RemoveField(model_name="legalizacion", name="origen"),
        migrations.RemoveField(model_name="legalizacion", name="mensaje_id_correo"),
    ]
