"""
Evaluation Module
Computes Precision@K and NDCG@K for the content-based recommender
using genre overlap as the relevance signal.
"""

import os
import sys
import numpy as np
import pandas as pd


# Ensure src is on path
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(BASE_DIR, "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from recommendation_engine import recommend, load_model


def _genre_set(genre_str):
    """Convert a genre string into a set of normalized tokens."""
    if pd.isna(genre_str) or not str(genre_str).strip():
        return set()
    raw = str(genre_str).lower()
    for sep in [",", "/", "-", "&", "|"]:
        raw = raw.replace(sep, " ")
    return {g.strip() for g in raw.split() if g.strip()}


def genre_overlap(g1, g2):
    """Return True if two genre strings share at least one token."""
    return len(_genre_set(g1) & _genre_set(g2)) > 0


def dcg_at_k(relevances, k):
    """Compute Discounted Cumulative Gain at K."""
    rel = np.array(relevances[:k], dtype=float)
    if rel.size == 0:
        return 0.0
    positions = np.arange(1, rel.size + 1)
    discounts = np.log2(positions + 1)
    return float(np.sum(rel / discounts))


def query_metrics(title, k_values, genres, path):
    recs = recommend(title, max(k_values), path)
    query = title.strip().lower()
    tags = genres.get(query, set())
    hits = [bool(tags & genres[r["title"]]) for r in recs]
    # Only the first max(k) possible hits affect ideal DCG.
    possible = 0
    for candidate, other in genres.items():
        if candidate != query and not tags.isdisjoint(other):
            possible += 1
            if possible == max(k_values):
                break
    scores = {}
    for k in k_values:
        ideal = dcg_at_k([1] * possible, k)
        scores[f"Precision@{k}"] = sum(hits[:k]) / k
        scores[f"NDCG@{k}"] = dcg_at_k(hits, k) / ideal if ideal else 0
        scores[f"Returned@{k}"] = min(len(hits), k)
    return scores


def catalog_genres(path):
    df = load_model(path)[0]
    return dict(zip(df.title, df.genre.map(_genre_set)))


def precision_at_k(query_title, k=5, processed_csv_path=None):
    return query_metrics(query_title, [k], catalog_genres(processed_csv_path),
                         processed_csv_path)[f"Precision@{k}"]


def ndcg_at_k(query_title, k=5, processed_csv_path=None):
    return query_metrics(query_title, [k], catalog_genres(processed_csv_path),
                         processed_csv_path)[f"NDCG@{k}"]


def evaluate_system(k_values=(5, 10), sample_size=None, processed_csv_path=None):
    genres = catalog_genres(processed_csv_path)
    titles = list(genres)
    if sample_size and 0 < sample_size < len(titles):
        titles = np.random.default_rng(42).choice(titles, sample_size, replace=False).tolist()
    rows, errors = {}, {}
    for title in titles:
        try:
            rows[title] = query_metrics(title, k_values, genres, processed_csv_path)
        except Exception as exc:
            errors[title] = str(exc)
    if not rows:
        raise RuntimeError(f"No queries succeeded: {errors}")
    data = pd.DataFrame.from_dict(rows, orient="index")
    results = data.mean().round(4).to_dict()
    results.update(data.std(ddof=0).round(4).add_suffix("_std").to_dict())
    empty = data[f"Returned@{max(k_values)}"].eq(0)
    results.update(n_evaluated=len(rows), errors=errors, empty=int(empty.sum()),
                   query_coverage=float((~empty).mean()))
    return results, list(rows)


if __name__ == "__main__":
    import json
    print(json.dumps(evaluate_system(sample_size=200)[0], indent=2))
