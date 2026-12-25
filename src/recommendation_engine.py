"""
Recommendation Engine Module
Builds TF-IDF vectors from combined_features and computes cosine similarity.
Provides a recommend() function to fetch similar titles.
"""

import os
from functools import lru_cache
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.feature_extraction.text import TfidfVectorizer

CATALOG = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "processed", "entertainment_data.csv")
FEATURE_WEIGHTS = {"title": 2.5, "genre": 1.0, "keywords": 2.0,
                   "cast": 1.0, "description": 1.5, "language": 0.1}
SCORE_DENOMINATOR = sum(weight * weight for weight in FEATURE_WEIGHTS.values())
MIN_SCORE = 0.06
RECENT_DETAIL_MIN_SCORE = 0.01
MATCH_FIELDS = {
    "title": "Similar title wording",
    "genre": "Shared genres",
    "keywords": "Shared keywords",
    "cast": "Shared cast",
    "description": "Similar plot details",
    "language": "Same language",
}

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
    fields = df[["title", "genre", "keywords", "cast", "description", "language"]].astype("string").fillna("").astype(str)
    duplicate_genres = fields["keywords"].str.strip().eq(fields["genre"].str.strip())
    fields.loc[duplicate_genres, "keywords"] = ""
    specs = {
        "title": TfidfVectorizer(stop_words="english", max_features=20000,
                                 ngram_range=(1, 2), sublinear_tf=True),
        "genre": TfidfVectorizer(stop_words="english", max_features=5000),
        "keywords": TfidfVectorizer(stop_words="english", max_features=20000,
                                    ngram_range=(1, 2), sublinear_tf=True),
        "cast": TfidfVectorizer(stop_words="english", max_features=20000),
        "description": TfidfVectorizer(stop_words="english", max_features=30000,
                                       sublinear_tf=True),
        "language": TfidfVectorizer(stop_words="english", max_features=1000),
    }
    active = [(name, spec, name) for name, spec in specs.items()
              if any(spec.build_analyzer()(value) for value in fields[name])]
    vectorizer = ColumnTransformer(active,
        transformer_weights={name: FEATURE_WEIGHTS[name] for name, _, _ in active},
        sparse_threshold=1.0)
    recent = df.get("recent_low_vote", pd.Series(False, index=df.index)).fillna(False).to_numpy(dtype=bool)
    vectorizer.fit(fields.loc[~recent])
    matrix = vectorizer.transform(fields)
    df.index = pd.Index(df.title.str.lower(), name="key")
    if not df.index.is_unique or df.index.hasnans:
        raise ValueError("Missing or ambiguous title")
    return df, vectorizer, matrix


def recommend(title, top_n=5, processed_csv_path=None, *, source="all", genre="all",
              language="all", rating=0):
    """Rank eligible titles by cosine, breaking ties in catalog order."""
    df, vectorizer, matrix = load_model(processed_csv_path)
    idx = df.index.get_indexer([title.strip().lower()])[0]
    if idx < 0 or top_n <= 0:
        return []
    # Average per-field cosine scores so missing metadata cannot inflate a match.
    scores = ((matrix @ matrix[idx].T).toarray().ravel() / SCORE_DENOMINATOR).round(8)
    scores[idx] = -1
    eligible = scores >= MIN_SCORE
    if "recent_low_vote" in df and df["recent_low_vote"].any():
        detail = np.zeros(len(df))
        for field in ("keywords", "cast", "description"):
            bounds = vectorizer.output_indices_.get(field)
            if isinstance(bounds, slice):
                detail += (matrix[:, bounds] @ matrix[idx, bounds].T).toarray().ravel()
        eligible &= ~df["recent_low_vote"].fillna(False).to_numpy(dtype=bool) | (detail / SCORE_DENOMINATOR >= RECENT_DETAIL_MIN_SCORE)
    for field, value in (("source", source), ("genre", genre), ("language", language)):
        if value and value.lower() != "all":
            eligible &= df[field].fillna("").str.lower().str.split().map(
                lambda tokens: value.lower() in tokens).to_numpy(dtype=bool)
    if rating:
        eligible &= df.rating.fillna(0).to_numpy() >= rating
    candidates = np.flatnonzero(eligible)
    ordered = candidates[np.argsort(-scores[candidates], kind="stable")]
    if "recent_low_vote" in df:
        recent = df["recent_low_vote"].fillna(False).to_numpy(dtype=bool)
        ordered = np.concatenate((ordered[~recent[ordered]], ordered[recent[ordered]]))
    ranked = ordered[:top_n]
    results = []
    for i in ranked:
        score = scores[i]
        row = df.iloc[i]
        contributions = {}
        for field, label in MATCH_FIELDS.items():
            bounds = vectorizer.output_indices_.get(field)
            if isinstance(bounds, slice):
                contributions[label] = float(
                    (matrix[i, bounds] @ matrix[idx, bounds].T).toarray().ravel()[0]
                )
        match_reason = max(contributions, key=contributions.get) if contributions and max(contributions.values()) > 0 else "Shared content"
        results.append({
            "title": row.get("title", ""),
            "genre": row.get("genre", ""),
            "rating": row.get("rating", None),
            "description": row.get("description", ""),
            "similarity_score": float(score),
            "match_reason": match_reason,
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
