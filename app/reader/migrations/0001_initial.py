import uuid
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = [("reading_sessions", "0001_initial"),
                    migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [migrations.CreateModel(name="AudioAsset", fields=[
        ("token", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
        ("filename", models.CharField(max_length=80)),
        ("content_type", models.CharField(max_length=30)),
        ("expires_at", models.DateTimeField()),
        ("session", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to="reading_sessions.readingsession")),
        ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to=settings.AUTH_USER_MODEL)),
    ])]
