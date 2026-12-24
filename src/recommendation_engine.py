"""
Recommendation Engine Module
Builds TF-IDF vectors from combined_features and computes cosine similarity.
Provides a recommend() function to fetch similar titles.
"""

import os
from functools import lru_cache
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer

CATALOG = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "processed", "entertainment_data.csv")
MIN_SCORE = 0.23

def load_model(processed_csv_path=None):
    path = processed_csv_path or CATALOG
    return _fit(path, os.stat(path).st_mtime_ns)


@lru_cache(maxsize=1)
def _fit(processed_csv_path, modified_ns):
    df = pd.read_csv(processed_csv_path)
    # Ensure combined_features exists
    if "combined_features" not in df.columns:
        raise ValueError("Dataset missing 'combined_features' column. Run preprocessing first.")

    if df["combined_features"].fillna("").str.strip().eq("").any() or not df["title"].is_unique:
        raise ValueError("Empty features or duplicate titles")
    vectorizer = TfidfVectorizer(stop_words="english", max_features=5000)
    matrix = vectorizer.fit_transform(df["combined_features"])
    df.index = pd.Index(df.title.str.lower(), name="key")
    if not df.index.is_unique or df.index.hasnans:
        raise ValueError("Missing or ambiguous title")
    return df, vectorizer, matrix


def recommend(title, top_n=5, processed_csv_path=None, *, source="all", genre="all",
              language="all", rating=0):
    """Rank eligible titles by cosine, breaking ties in catalog order."""
    df, _, matrix = load_model(processed_csv_path)
    idx = df.index.get_indexer([title.strip().lower()])[0]
    if idx < 0 or top_n <= 0:
        return []
    # TF-IDF rows already have unit length.
    scores = (matrix @ matrix[idx].T).toarray().ravel().round(8)
    scores[idx] = -1
    eligible = scores >= MIN_SCORE
    for field, value in (("source", source), ("genre", genre), ("language", language)):
        if value and value.lower() != "all":
            eligible &= df[field].fillna("").str.lower().str.split().map(
                lambda tokens: value.lower() in tokens).to_numpy(dtype=bool)
    if rating:
        eligible &= df.rating.fillna(0).to_numpy() >= rating
    candidates = np.flatnonzero(eligible)
    ranked = candidates[np.argsort(-scores[candidates], kind="stable")[:top_n]]
    results = []
    for i in ranked:
        score = scores[i]
        row = df.iloc[i]
        results.append({
            "title": row.get("title", ""),
            "genre": row.get("genre", ""),
            "rating": row.get("rating", None),
            "description": row.get("description", ""),
            "similarity_score": float(score),
            "source": row.get("source", ""),
            "language": row.get("language", ""),
            "duration": row.get("duration", None),
            "episodes": row.get("episodes", None),
            "poster_url": row.get("poster_url", ""),
        })
    return results


if __name__ == "__main__":
    import sys
    test_title = sys.argv[1] if len(sys.argv) > 1 else "the godfather"
    recs = recommend(test_title, top_n=5)
    print(f"Recommendations for '{test_title}':")
    for r in recs:
        print(f"  {r['title']} | sim={r['similarity_score']} | genre={r['genre']} | rating={r['rating']}")
