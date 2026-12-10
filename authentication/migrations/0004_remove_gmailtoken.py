from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("authentication", "0003_alter_gmailtoken_access_token_and_more"),
    ]

    operations = [migrations.DeleteModel(name="GmailToken")]
