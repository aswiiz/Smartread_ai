import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models
import app.reading_sessions.models


class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [migrations.CreateModel(
        name="ReadingSession",
        fields=[
            ("id", models.CharField(default=app.reading_sessions.models.new_session_id, editable=False, max_length=40, primary_key=True, serialize=False)),
            ("state", models.CharField(choices=[(s, s) for s in app.reading_sessions.models.STATES], default="idle", max_length=30)),
            ("page_number", models.PositiveIntegerField(default=0)),
            ("is_active", models.BooleanField(default=True)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("updated_at", models.DateTimeField(auto_now=True)),
            ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="reading_sessions", to=settings.AUTH_USER_MODEL)),
        ],
        options={"constraints": [models.UniqueConstraint(condition=models.Q(("is_active", True)), fields=("user",), name="one_active_session_per_user")]},
    )]
