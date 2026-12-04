import csv
import io
import threading
from datetime import datetime

from django.db import connection
from django.http import HttpResponse
from django.utils import timezone
from rest_framework.decorators import api_view, parser_classes
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework.response import Response

from .models import ImportBatch, Label, Review
from .processor import process_batch


def active_batch():
    return ImportBatch.objects.filter(status="processing").order_by("-id").first()


@api_view(["GET"])
def health(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        return Response({"status": "ok", "database": "connected"})
    except Exception as exc:
        return Response({"status": "error", "detail": str(exc)}, status=503)


@api_view(["GET"])
def status(request):
    batch = ImportBatch.objects.order_by("-id").first()
    if not batch:
        return Response({"status": "empty", "processed_reviews": 0, "total_reviews": 0})
    return Response({
        "status": batch.status,
        "processed_reviews": batch.processed_reviews,
        "total_reviews": batch.total_reviews,
        "error": batch.error_message,
    })


def parse_date(value):
    value = (value or "").strip()
    if not value:
        return None
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    return None


@api_view(["POST"])
@parser_classes([MultiPartParser, FormParser])
def import_reviews(request):
    if active_batch():
        return Response({"error": "An import is already processing. Wait for it to finish."}, status=409)
    uploaded = request.FILES.get("file")
    if not uploaded:
        return Response({"error": "Upload a CSV using multipart field 'file'."}, status=400)
    if uploaded.size > 8 * 1024 * 1024:
        return Response({"error": "CSV must be smaller than 8 MB."}, status=400)
    try:
        raw = uploaded.read().decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(raw))
        required = {"review_id", "date", "city", "platform", "rating", "review_text"}
        headers = {h.strip() for h in (reader.fieldnames or [])}
        if not required.issubset(headers):
            return Response({"error": "CSV must contain: " + ", ".join(sorted(required))}, status=400)
        rows = list(reader)
        if not rows:
            return Response({"error": "The CSV contains no review rows."}, status=400)
        if len(rows) > 1000:
            return Response({"error": "A maximum of 1,000 reviews can be imported at once."}, status=400)
        normalized = []
        for row in rows:
            row = {(k or "").strip(): (v or "").strip() for k, v in row.items()}
            if not row.get("review_id"):
                continue
            try:
                rating = float(row["rating"]) if row.get("rating") else None
            except ValueError:
                rating = None
            normalized.append({
                "review_id": row["review_id"],
                "date": parse_date(row.get("date")),
                "city": row.get("city", "")[:120],
                "platform": row.get("platform", "")[:120],
                "rating": rating,
                "review_text": row.get("review_text", ""),
            })
        if not normalized:
            return Response({"error": "No rows with a review_id were found."}, status=400)
    except UnicodeDecodeError:
        return Response({"error": "Could not read CSV as UTF-8. Save it as UTF-8 and retry."}, status=400)
    except Exception as exc:
        return Response({"error": f"Invalid CSV: {exc}"}, status=400)

    # Replace the previous dataset so the dashboard always represents the latest import.
    ImportBatch.objects.all().delete()
    batch = ImportBatch.objects.create(status="processing", total_reviews=len(normalized))
    Review.objects.bulk_create([Review(batch=batch, **row) for row in normalized])
    thread = threading.Thread(target=process_batch, args=(batch.id,), daemon=True)
    thread.start()
    return Response({"message": "Import accepted. Processing started.", "batch_id": batch.id, "total_reviews": len(normalized)}, status=202)


@api_view(["GET"])
def dashboard(request):
    batch = ImportBatch.objects.order_by("-id").first()
    if not batch:
        return Response({"status": "empty", "themes": [], "total_reviews": 0, "total_labels": 0})
    if batch.status == "processing":
        return Response({"status": "processing", "themes": [], "total_reviews": batch.total_reviews,
                         "processed_reviews": batch.processed_reviews})
    labels = Label.objects.filter(review__batch=batch).select_related("review")
    grouped = {}
    for label in labels:
        item = grouped.setdefault(label.theme, {
            "theme": label.theme, "count": 0, "positive": 0, "negative": 0, "neutral": 0, "sub_themes": {}
        })
        item["count"] += 1
        item[label.sentiment] += 1
        sub = item["sub_themes"].setdefault(label.sub_theme or "Other", 0)
        item["sub_themes"][label.sub_theme or "Other"] = sub + 1
    themes = sorted(grouped.values(), key=lambda x: x["count"], reverse=True)
    return Response({
        "status": batch.status,
        "total_reviews": batch.total_reviews,
        "total_labels": labels.count(),
        "themes": themes,
        "cities": list(Review.objects.filter(batch=batch).exclude(city="").values_list("city", flat=True).distinct()),
        "platforms": list(Review.objects.filter(batch=batch).exclude(platform="").values_list("platform", flat=True).distinct()),
    })


@api_view(["GET"])
def theme_reviews(request, theme):
    batch = ImportBatch.objects.order_by("-id").first()
    if not batch or batch.status != "completed":
        return Response({"reviews": []})
    qs = Review.objects.filter(batch=batch, labels__theme=theme).distinct()
    city = request.query_params.get("city")
    platform = request.query_params.get("platform")
    sentiment = request.query_params.get("sentiment")
    if city:
        qs = qs.filter(city=city)
    if platform:
        qs = qs.filter(platform=platform)
    if sentiment:
        qs = qs.filter(labels__theme=theme, labels__sentiment=sentiment)
    result = []
    for review in qs.order_by("-date", "review_id")[:300]:
        label_rows = list(review.labels.filter(theme=theme).values("sub_theme", "sentiment"))
        result.append({
            "review_id": review.review_id, "date": review.date.isoformat() if review.date else "",
            "city": review.city, "platform": review.platform, "rating": review.rating,
            "review_text": review.review_text, "labels": label_rows,
        })
    return Response({"reviews": result})


@api_view(["GET"])
def trends(request):
    batch = ImportBatch.objects.order_by("-id").first()
    if not batch or batch.status != "completed":
        return Response({"trends": []})
    theme = request.query_params.get("theme")
    qs = Label.objects.filter(review__batch=batch).select_related("review")
    if theme:
        qs = qs.filter(theme=theme)
    grouped = {}
    for label in qs:
        if not label.review.date:
            continue
        key = label.review.date.strftime("%Y-%m")
        row = grouped.setdefault(key, {"month": key, "positive": 0, "negative": 0, "neutral": 0})
        row[label.sentiment] += 1
    return Response({"trends": [grouped[k] for k in sorted(grouped)]})


@api_view(["GET"])
def export_labels(request):
    batch = ImportBatch.objects.order_by("-id").first()
    if not batch or batch.status != "completed":
        return Response({"error": "Labels are not ready. Wait until processing is complete."}, status=409)
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="labels.csv"'
    writer = csv.writer(response)
    writer.writerow(["review_id", "theme", "sub_theme", "sentiment"])
    labels = Label.objects.filter(review__batch=batch).select_related("review").order_by("review__review_id", "theme")
    for label in labels:
        writer.writerow([label.review.review_id, label.theme, label.sub_theme, label.sentiment])
    return response
