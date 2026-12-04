# Zesto Customer Review Intelligence

A Dockerized review-analysis dashboard built with React, Django REST Framework and PostgreSQL. Import up to 1,000 reviews, discover themes and sub-themes, inspect sentiment by theme, filter reviews, view sentiment trends, and export labels for evaluation.

## Run locally

1. Install Docker Desktop.
2. Copy `.env.example` to `.env`. Leave `GROQ_API_KEY` empty to use the built-in local fallback, or add a Groq API key for LLM-assisted labeling.
3. Run `docker compose up --build`.
4. Open `http://localhost:5173`. API health: `http://localhost:8000/api/health`.

Migrations run automatically when the backend starts. The app and database are started by Compose.

## Product decision and feature

The dashboard organizes feedback around discovered themes rather than a fixed list of business categories. A review can belong to multiple themes, and sentiment is assigned separately for each review-theme pair. The extra feature is a date-based sentiment trend view, which helps reveal whether customer experience is improving or declining. The no-key fallback uses data-derived phrase grouping and a compact sentiment lexicon; an optional Groq model improves semantic grouping and multilingual interpretation. The fallback is intentionally transparent and does not claim the accuracy of an LLM.

## Architecture and processing

React calls the Django REST API. Django validates and stores imported reviews in PostgreSQL, then processes them in a background thread. The optional Groq call and the local fallback both produce the same normalized label format. Processing state is stored in the database; export returns a non-200 response while processing is active. The export has one row per `(review_id, theme)` pair.

## Evaluation

Place the supplied `reviews.csv` and `labels.csv` in `data/` and the supplied `check_labels.py` in the repository root. After importing `data/reviews.csv` through the UI, run:

```bash
curl -s http://localhost:8000/api/export/labels.csv > my_labels.csv
python3 check_labels.py my_labels.csv
```

Record the theme F1 and sentiment accuracy printed by the evaluator; do not report guessed scores. Review the two largest sources of error by comparing exported labels with `data/labels.csv`.

## AI tools and next steps

AI assistance was used to scaffold and review implementation. Next steps: move background work to a durable task queue, add human correction of labels, improve multilingual evaluation, and persist model/version metadata for reproducibility.
