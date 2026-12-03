from __future__ import annotations

import csv
import os
import sqlite3
from contextlib import closing
from pathlib import Path

import numpy as np
from flask import Flask, jsonify, render_template, request
from scipy.sparse import csr_matrix, load_npz

APP_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("ARTIFACT_DIR", APP_DIR / "deployment_artifacts"))
app = Flask(__name__, template_folder=str(APP_DIR / "templates"), static_folder=str(APP_DIR / "static"))


def load_rows(filename: str) -> list[dict[str, str]]:
    path = DATA_DIR / filename
    if not path.exists():
        raise FileNotFoundError(f"Missing app data file: {path}")
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


catalog_rows = load_rows("catalog.csv")
catalog = {row["ISBN"]: row for row in catalog_rows}
item_to_index = {row["ISBN"]: index for index, row in enumerate(catalog_rows)}
book_count = len(catalog_rows)
S_item = load_npz(DATA_DIR / "S_item.npz").tocsr()
S_content = load_npz(DATA_DIR / "S_content.npz").tocsr()
popular_rows = load_rows("popular.csv")
recommendation_db = DATA_DIR / "recommendations.sqlite3"
if not recommendation_db.exists():
    raise FileNotFoundError(f"Missing personalized recommendations database: {recommendation_db}")
with closing(sqlite3.connect(recommendation_db)) as connection:
    personalized_user_count = connection.execute(
        "SELECT COUNT(DISTINCT user_id) FROM recommendations"
    ).fetchone()[0]


@app.context_processor
def inject_catalog_count():
    return {"catalog_count": book_count}


def format_book(isbn: str, rank: int, score: float | None = None) -> dict:
    book = catalog.get(isbn, {})
    return {
        "rank": rank,
        "isbn": isbn,
        "title": book.get("Book-Title") or "Title unavailable",
        "author": book.get("Book-Author") or "Author unavailable",
        "publisher": book.get("Publisher") or "",
        "score": score,
    }


def get_user_recommendations(user_id: str, limit: int = 10) -> tuple[list[dict], str]:
    with closing(sqlite3.connect(recommendation_db)) as connection:
        rows = connection.execute(
            "SELECT rank, isbn FROM recommendations WHERE user_id = ? ORDER BY rank LIMIT ?",
            (user_id.strip(), limit),
        ).fetchall()
    if rows:
        return [format_book(isbn, rank) for rank, isbn in rows], "Personalized recommendations"
    rows = popular_rows[:limit]
    return [format_book(row["ISBN"], int(row["Rank"])) for row in rows], "Popular books"


def get_similar_books(seed_isbns: list[str], limit: int = 10) -> list[dict]:
    indices = [item_to_index[isbn] for isbn in seed_isbns]
    seed = csr_matrix(
        (np.ones(len(indices), dtype=np.float32),
         (np.zeros(len(indices), dtype=np.int32), np.asarray(indices, dtype=np.int32))),
        shape=(1, book_count),
    )
    scores = (0.70 * (seed @ S_item) + 0.30 * (seed @ S_content)).toarray().ravel()
    scores[indices] = -np.inf
    order = np.argsort(scores)[::-1]
    seed_titles = {
        ((catalog[isbn].get("Book-Title") or "").strip().casefold(),
         (catalog[isbn].get("Book-Author") or "").strip().casefold())
        for isbn in seed_isbns
    }
    seen_titles = set(seed_titles)
    results = []
    for index in order:
        if not np.isfinite(scores[index]):
            continue
        row = catalog_rows[int(index)]
        title_key = ((row.get("Book-Title") or "").strip().casefold(),
                     (row.get("Book-Author") or "").strip().casefold())
        if title_key in seen_titles:
            continue
        seen_titles.add(title_key)
        results.append(format_book(row["ISBN"], len(results) + 1, float(scores[index])))
        if len(results) == limit:
            break
    return results


@app.get("/")
def home():
    return render_template(
        "index.html", mode="similar", selected_books=[], books=[], source=None,
        user_id="", error=None,
    )


@app.get("/api/book-search")
def book_search():
    query = request.args.get("q", "").strip().casefold()
    if len(query) < 2:
        return jsonify([])
    matches = []
    for row in catalog_rows:
        title = (row.get("Book-Title") or "").casefold()
        author = (row.get("Book-Author") or "").casefold()
        if query in title or query in author:
            matches.append(row)
    matches.sort(key=lambda row: -int(row.get("Popularity") or 0))
    return jsonify([
        {"isbn": row["ISBN"], "title": row.get("Book-Title") or "Title unavailable",
         "author": row.get("Book-Author") or "Author unavailable"}
        for row in matches[:12]
    ])


@app.post("/similar")
def similar():
    selected_isbns = list(dict.fromkeys(request.form.getlist("isbn")))
    error = None
    if not selected_isbns:
        error = "Choose at least one book."
    elif len(selected_isbns) > 5:
        error = "Choose up to five books."
    elif any(isbn not in item_to_index for isbn in selected_isbns):
        error = "One of the selected books is not in the catalogue. Search and select it again."
    selected_books = [catalog[isbn] for isbn in selected_isbns if isbn in catalog]
    books = get_similar_books(selected_isbns) if error is None else []
    return render_template(
        "index.html", mode="similar", selected_books=selected_books, books=books,
        source="Similar to your selection" if books else None, user_id="", error=error,
    )


@app.post("/recommend")
def recommend():
    user_id = request.form.get("user_id", "").strip()
    if not user_id:
        return render_template(
            "index.html", mode="user", selected_books=[], books=[], source=None,
            user_id="", error="Enter a user ID.",
        )
    books, source = get_user_recommendations(user_id)
    return render_template(
        "index.html", mode="user", selected_books=[], books=books,
        source=source, user_id=user_id, error=None,
    )


@app.get("/healthz")
def healthz():
    return {"status": "ok", "catalog_books": book_count,
            "personalized_users": personalized_user_count}


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5000")), debug=False)
