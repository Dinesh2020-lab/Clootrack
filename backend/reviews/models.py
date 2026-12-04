from django.db import models


class ImportBatch(models.Model):
    STATUS_CHOICES = [("processing", "Processing"), ("completed", "Completed"), ("failed", "Failed")]
    created_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="processing")
    total_reviews = models.PositiveIntegerField(default=0)
    processed_reviews = models.PositiveIntegerField(default=0)
    error_message = models.TextField(blank=True, default="")


class Review(models.Model):
    review_id = models.CharField(max_length=100, unique=True)
    date = models.DateField(null=True, blank=True)
    city = models.CharField(max_length=120, blank=True, default="")
    platform = models.CharField(max_length=120, blank=True, default="")
    rating = models.FloatField(null=True, blank=True)
    review_text = models.TextField(blank=True, default="")
    batch = models.ForeignKey(ImportBatch, on_delete=models.CASCADE, related_name="reviews")
    created_at = models.DateTimeField(auto_now_add=True)


class Label(models.Model):
    SENTIMENTS = [("positive", "Positive"), ("negative", "Negative"), ("neutral", "Neutral")]
    review = models.ForeignKey(Review, on_delete=models.CASCADE, related_name="labels")
    theme = models.CharField(max_length=120)
    sub_theme = models.CharField(max_length=160, blank=True, default="")
    sentiment = models.CharField(max_length=12, choices=SENTIMENTS, default="neutral")

    class Meta:
        unique_together = ("review", "theme", "sub_theme")
        ordering = ["theme", "sub_theme"]
