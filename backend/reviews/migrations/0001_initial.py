from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [
        migrations.CreateModel(
            name="ImportBatch",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("status", models.CharField(choices=[("processing", "Processing"), ("completed", "Completed"), ("failed", "Failed")], default="processing", max_length=20)),
                ("total_reviews", models.PositiveIntegerField(default=0)),
                ("processed_reviews", models.PositiveIntegerField(default=0)),
                ("error_message", models.TextField(blank=True, default="")),
            ],
        ),
        migrations.CreateModel(
            name="Review",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("review_id", models.CharField(max_length=100, unique=True)),
                ("date", models.DateField(blank=True, null=True)),
                ("city", models.CharField(blank=True, default="", max_length=120)),
                ("platform", models.CharField(blank=True, default="", max_length=120)),
                ("rating", models.FloatField(blank=True, null=True)),
                ("review_text", models.TextField(blank=True, default="")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("batch", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="reviews", to="reviews.importbatch")),
            ],
        ),
        migrations.CreateModel(
            name="Label",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("theme", models.CharField(max_length=120)),
                ("sub_theme", models.CharField(blank=True, default="", max_length=160)),
                ("sentiment", models.CharField(choices=[("positive", "Positive"), ("negative", "Negative"), ("neutral", "Neutral")], default="neutral", max_length=12)),
                ("review", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="labels", to="reviews.review")),
            ],
            options={"ordering": ["theme", "sub_theme"], "unique_together": {("review", "theme", "sub_theme")}},
        ),
    ]
