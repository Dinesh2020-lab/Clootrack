"""Theme discovery and sentiment labeling.

When GROQ_API_KEY is configured, Groq performs semantic multi-theme labeling.
Without a key, a lightweight local fallback discovers phrase clusters from the
uploaded corpus; it does not use a fixed business-theme taxonomy.
"""
import json
import re
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime

from django.conf import settings
from django.db import close_old_connections, transaction

from .models import ImportBatch, Label, Review

STOP = {
    "the", "and", "but", "was", "were", "are", "is", "it", "this", "that", "for",
    "with", "from", "very", "too", "not", "no", "to", "of", "in", "on", "at", "my",
    "i", "we", "they", "you", "he", "she", "a", "an", "as", "so", "had", "have",
    "has", "be", "been", "do", "did", "does", "our", "their", "me", "us", "food",
    "order", "zesto", "please", "just", "today", "yesterday", "also", "when", "what",
}
POSITIVE = {
    "good", "great", "excellent", "amazing", "awesome", "fresh", "tasty", "delicious",
    "perfect", "fast", "quick", "friendly", "polite", "love", "loved", "nice", "hot",
    "helpful", "accurate", "satisfied", "wonderful", "best", "on-time", "smooth",
}
NEGATIVE = {
    "bad", "worst", "poor", "late", "delay", "delayed", "cold", "stale", "missing",
    "wrong", "broken", "rude", "dirty", "leak", "leaking", "refund", "damaged",
    "disappointed", "disgusting", "slow", "unresponsive", "cancelled", "canceled",
    "spoiled", "overpriced", "incorrect", "issue", "problem", "terrible", "awful",
}
MEANINGLESS = re.compile(r"^[\W_.,!?-]*$")


def clean_words(text):
    return re.findall(r"[a-zA-Z][a-zA-Z'-]{2,}", (text or "").lower())


def sentiment_for(text):
    words = set(clean_words(text))
    score = len(words & POSITIVE) - len(words & NEGATIVE)
    if score > 0:
        return "positive"
    if score < 0:
        return "negative"
    return "neutral"


def local_labels(reviews):
    """Data-driven phrase clusters; theme vocabulary is derived from this import."""
    phrase_counts = Counter()
    review_phrases = {}
    for review in reviews:
        words = [w for w in clean_words(review.review_text) if w not in STOP]
        phrases = []
        for i, word in enumerate(words):
            phrases.append(word)
            if i + 1 < len(words):
                phrases.append(word + " " + words[i + 1])
        phrase_counts.update(set(phrases))
        review_phrases[review.id] = set(phrases)

    # Keep corpus-supported terms; frequent terms become dynamically discovered themes.
    candidates = [p for p, count in phrase_counts.most_common(35) if count >= 2]
    if not candidates:
        candidates = [p for p, count in phrase_counts.most_common(12)]
    # Prefer multi-word phrases and suppress single-word terms contained in them.
    candidates.sort(key=lambda p: (len(p.split()) == 1, -phrase_counts[p]))
    selected = []
    for phrase in candidates:
        if len(selected) >= 14:
            break
        if any(phrase in existing and len(existing.split()) > len(phrase.split()) for existing in selected):
            continue
        selected.append(phrase)

    result = {}
    for review in reviews:
        text = review.review_text or ""
        if not text.strip() or MEANINGLESS.match(text.strip()):
            result[review.id] = [{"theme": "NONE", "sub_theme": "NONE", "sentiment": "neutral"}]
            continue
        matched = []
        words = set(clean_words(text))
        lower = text.lower()
        for phrase in selected:
            if phrase in lower or (len(phrase.split()) == 1 and phrase in words):
                matched.append(phrase)
        # If no discovered phrase matches, use the most informative word in this review.
        if not matched:
            informative = [w for w in clean_words(text) if w not in STOP]
            if informative:
                matched = [Counter(informative).most_common(1)[0][0]]
        # At most three distinct aspects per review.
        matched = matched[:3]
        if not matched:
            result[review.id] = [{"theme": "NONE", "sub_theme": "NONE", "sentiment": "neutral"}]
            continue
        labels = []
        for phrase in matched:
            theme = phrase.title()
            labels.append({
                "theme": theme[:120],
                "sub_theme": phrase.title()[:160],
                "sentiment": sentiment_for(text),
            })
        result[review.id] = labels
    return result


def groq_labels(reviews, existing_themes):
    payload_reviews = [{"review_id": r.review_id, "text": r.review_text} for r in reviews]
    prompt = f"""Analyze customer reviews. Discover themes from the review content; do not force a fixed taxonomy.
Use existing theme names consistently when they fit: {json.dumps(existing_themes, ensure_ascii=False)}.
A review may have multiple themes. For meaningless text return exactly theme=NONE, sub_theme=NONE, sentiment=neutral.
Return ONLY valid JSON: {{"items":[{{"review_id":"...","labels":[{{"theme":"short theme","sub_theme":"specific aspect","sentiment":"positive|negative|neutral"}}]}}]}}.
Every review_id must appear exactly once. Use lower-case sentiment. Do not infer sentiment from star rating; use review text.
Reviews: {json.dumps(payload_reviews, ensure_ascii=False)}"""
    body = json.dumps({
        "model": settings.GROQ_MODEL,
        "temperature": 0.1,
        "messages": [
            {"role": "system", "content": "You are a careful review-labeling assistant. Output valid JSON only."},
            {"role": "user", "content": prompt},
        ],
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://api.groq.com/openai/v1/chat/completions",
        data=body,
        headers={"Authorization": f"Bearer {settings.GROQ_API_KEY}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=90) as response:
        data = json.loads(response.read().decode("utf-8"))
    content = data["choices"][0]["message"]["content"]
    content = re.sub(r"^```(?:json)?|```$", "", content.strip(), flags=re.I).strip()
    parsed = json.loads(content)
    output = {}
    for item in parsed.get("items", []):
        rid = item.get("review_id")
        labels = []
        for label in item.get("labels", []):
            theme = str(label.get("theme", "NONE")).strip() or "NONE"
            sub = str(label.get("sub_theme", "NONE")).strip() or "NONE"
            sent = str(label.get("sentiment", "neutral")).lower()
            if sent not in {"positive", "negative", "neutral"}:
                sent = "neutral"
            labels.append({"theme": theme[:120], "sub_theme": sub[:160], "sentiment": sent})
        output[rid] = labels or [{"theme": "NONE", "sub_theme": "NONE", "sentiment": "neutral"}]
    return output


def process_batch(batch_id):
    close_old_connections()
    try:
        batch = ImportBatch.objects.get(id=batch_id)
        reviews = list(batch.reviews.all().order_by("id"))
        # Keep each model request modest. Reuse discovered themes between batches.
        all_labels = {}
        known_themes = []
        if not settings.GROQ_API_KEY:
            # Discover phrase groups against the full imported corpus so theme names
            # stay consistent across the complete dataset, not just one small batch.
            corpus_labels = local_labels(reviews)
            for review in reviews:
                all_labels[review.id] = corpus_labels.get(
                    review.review_id,
                    [{"theme": "NONE", "sub_theme": "NONE", "sentiment": "neutral"}],
                )
            batch.processed_reviews = len(reviews)
            batch.save(update_fields=["processed_reviews"])
        else:
            for start in range(0, len(reviews), 20):
                group = reviews[start:start + 20]
                try:
                    labels = groq_labels(group, known_themes)
                except Exception:
                    # A temporary model/API failure should not prevent completion.
                    labels = local_labels(group)
                for review in group:
                    rows = labels.get(review.review_id) or [{"theme": "NONE", "sub_theme": "NONE", "sentiment": "neutral"}]
                    all_labels[review.id] = rows
                    for row in rows:
                        if row["theme"] != "NONE" and row["theme"] not in known_themes:
                            known_themes.append(row["theme"])
                batch.processed_reviews = min(start + len(group), len(reviews))
                batch.save(update_fields=["processed_reviews"])
        with transaction.atomic():
            Label.objects.filter(review__batch=batch).delete()
            for review in reviews:
                rows = all_labels.get(review.id, [])
                for row in rows:
                    Label.objects.create(
                        review=review,
                        theme=row["theme"],
                        sub_theme=row["sub_theme"],
                        sentiment=row["sentiment"],
                    )
            batch.status = "completed"
            batch.save(update_fields=["status", "processed_reviews"])
    except Exception as exc:
        try:
            ImportBatch.objects.filter(id=batch_id).update(status="failed", error_message=str(exc)[:1000])
        except Exception:
            pass
    finally:
        close_old_connections()
