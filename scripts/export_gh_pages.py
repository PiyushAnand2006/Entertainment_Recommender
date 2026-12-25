"""Build static copies from the Flask client and fitted catalog."""
import json
import sys
from pathlib import Path
import shutil
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from api_server import ARTWORK, poster_fields, app, clean_title, clean_description, map_source_display
from recommendation_engine import (load_model, MIN_SCORE, SCORE_DENOMINATOR,
                                   RECENT_DETAIL_MIN_SCORE, MATCH_FIELDS)

df, vectorizer, matrix = load_model()
matrix.sort_indices()
client = app.test_client()
app.testing = True
app.json.sort_keys = False
meta = client.get("/api/meta").get_json()
trends = client.get("/api/trends").get_json()
catalog_items = []
for i, (_, row) in enumerate(df.iterrows()):
    c_title = clean_title(row.get("title"))
    if not c_title:
        raise ValueError(f"Invalid display title at row {i}")
    r_val = pd.to_numeric(row.get("rating"), errors="coerce")
    r_float = float(r_val) if pd.notna(r_val) and r_val > 0 else None
    
    start, stop = matrix.indptr[i:i+2]
    keyword_start = vectorizer.output_indices_["keywords"].start
    description_stop = vectorizer.output_indices_["description"].stop
    detail = (matrix.indices[start:stop] >= keyword_start) & (matrix.indices[start:stop] < description_stop)
    catalog_items.append({
        "title": c_title,
        "genre": str(row.get("genre", "")).title() if pd.notna(row.get("genre")) else "Drama",
        "rating": r_float,
        "description": clean_description(row.get("description"), row.get("genre")),
        "source": map_source_display(row.get("source")),
        "language": str(row.get("language", "")).title() if pd.notna(row.get("language")) else "English",
        "duration": int(row["duration"]) if pd.notna(row.get("duration")) and row["duration"] > 0 else None,
        "episodes": int(row["episodes"]) if pd.notna(row.get("episodes")) and row["episodes"] > 0 else None,
        **poster_fields(row),
        "recent_low_vote": bool(row.get("recent_low_vote", False)),
        "indices": matrix.indices[start:stop].tolist(),
        "weights": matrix.data[start:stop].tolist(),
        "detail_indices": matrix.indices[start:stop][detail].tolist(),
        "detail_weights": matrix.data[start:stop][detail].tolist(),
    })

# Keep the home page independent of the recommendation vectors.
by_title = {item["title"].lower(): item for item in catalog_items}
featured = []
for film in ARTWORK["featured"]:
    item = by_title[film["title"]]
    if item["source"] != "tmdb":
        raise ValueError("Artwork and catalog are out of sync")
    featured.append({**film, "title": item["title"], "poster_url": item["poster_url"],
                     "duration": item["duration"], "rating": item["rating"],
                     "language": item["language"], "source": item["source"]})

collections = {"Top rated": trends["data"]}
used = {item["title"] for item in trends["data"]}
ranked = sorted(catalog_items, key=lambda item: item["rating"] or 0, reverse=True)
for label, genre in [("Science fiction", "science fiction"), ("Thrillers", "thriller"),
                     ("Animation", "animation"), ("Netflix originals", None)]:
    titles = []
    for item in ranked:
        if item["title"] in used or not (item.get("poster_path") or item["source"] == "tmdb"):
            continue
        if genre and genre not in item["genre"].lower():
            continue
        if not genre and item["source"] != "netflix":
            continue
        titles.append({key: item[key] for key in ("title", "source", "poster_url", "poster_path", "rating")
                       if key in item})
        if len(titles) == 16:
            break
    if len(titles) >= 6:
        collections[label] = titles
        used.update(item["title"] for item in titles)

home = {"featured": featured, "collections": collections}
catalog = {"cutoff": MIN_SCORE, "score_denominator": SCORE_DENOMINATOR,
           "recent_detail_min_score": RECENT_DETAIL_MIN_SCORE, "items": catalog_items}
catalog["field_ranges"] = {
    name: [bounds.start, bounds.stop]
    for name, bounds in vectorizer.output_indices_.items()
    if name in MATCH_FIELDS and isinstance(bounds, slice)
}
for name, data in (("home", home), ("catalog", catalog), ("meta", meta), ("trends", trends)):
    formatting = {"separators": (",", ":")} if name in ("home", "catalog") else {"indent": 2}
    payload = json.dumps(data, allow_nan=False, **formatting)
    for folder in (ROOT, ROOT / "public", ROOT / "docs"):
        (folder / "data").mkdir(parents=True, exist_ok=True)
        (folder / "data" / f"{name}.json").write_text(payload, encoding="utf-8")
for folder in (ROOT, ROOT / "public", ROOT / "docs"):
    for asset in ("index.html", "styles.css", "app.js"):
        shutil.copyfile(ROOT / "src/static" / asset, folder / asset)
print(f"Exported {len(catalog_items)} titles")
