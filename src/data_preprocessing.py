"""
Data Preprocessing Module
Loads NetflixOriginals.xlsx, imdb_top_1000.xlsx, and TMDB_movie_dataset_v11.csv,
standardizes columns, cleans text, creates combined_features,
and saves the processed dataset.
"""

import pandas as pd
import numpy as np
import re
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NETFLIX = ROOT / "NetflixOriginals.xlsx"
IMDB = ROOT / "imdb_top_1000.xlsx"
TMDB = ROOT / "data/raw/TMDB_movie_dataset_v11.csv"
CATALOG = ROOT / "data/processed/entertainment_data.csv"
SNAPSHOT = "6dd72eae8e3ecef9c6663a779a098f9b76477f7512f7a569b8f45afd32b39b6b"


HINDI_IMDB_TITLES = {
    "3 idiots", "a wednesday", "airlift", "anand", "andaz apna apna",
    "andhadhun", "baby", "badhaai ho", "bajrangi bhaijaan", "barfi",
    "bhaag milkha bhaag", "black", "chak de india", "chhichhore", "dangal",
    "dev d", "dil bechara", "dil chahta hai", "dilwale dulhania le jayenge",
    "gangs of wasseypur", "gully boy", "haider", "hera pheri", "jab we met",
    "kahaani", "kai po che", "kal ho naa ho",
    "lagaan once upon a time in india", "lage raho munna bhai",
    "m s dhoni the untold story", "munna bhai m b b s", "my name is khan",
    "omg oh my god", "paan singh tomar", "pink", "pk", "queen", "raazi",
    "rang de basanti", "rockstar", "sholay", "special chabbis",
    "swades we the people", "taare zameen par", "talvar", "the lunchbox",
    "udaan", "udta punjab", "uri the surgical strike", "veer zaara",
    "vicky donor", "zindagi na milegi dobara",
}

IMDB_LANGUAGE_OVERRIDES = {
    **{title: "hindi" for title in HINDI_IMDB_TITLES},
    "b hubali the beginning": "telugu",
    "baahubali 2 the conclusion": "telugu",
    "drishyam": "malayalam",
    "soorarai pottru": "tamil",
    "vikram vedha": "tamil",
}

TMDB_POSTER_BASE_URL = "https://image.tmdb.org/t/p/w500"
TMDB_MIN_VOTE_COUNT = 200


def clean_text(text):
    """Lowercase, remove special chars, extra spaces."""
    if pd.isna(text):
        return ""
    text = str(text).lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def load_netflix(path):
    df = pd.read_excel(path)
    df = df.rename(columns={
        "Title": "title",
        "Genre": "genre",
        "Language": "language",
        "Length": "duration",
        "EpisodesParsed": "episodes",
    })
    # Netflix lacks description, cast, rating -> fill defaults or infer
    df["description"] = ""
    # Use GenreLabels as keywords proxy if available
    if "GenreLabels" in df.columns:
        df["keywords"] = df["GenreLabels"].fillna("").astype(str)
    else:
        df["keywords"] = df["genre"].fillna("").astype(str)
    df["cast"] = ""
    df["rating"] = np.nan
    df["source"] = "netflix"
    df["poster_url"] = ""
    return df


def load_imdb(path):
    df = pd.read_excel(path)
    df = df.rename(columns={
        "Series_Title": "title",
        "Genre": "genre",
        "Runtime": "duration",
        "Overview": "description",
        "IMDB_Rating": "rating",
        "Poster_Link": "poster_url",
    })
    # No language column in IMDB dataset; assume English for most top IMDB entries
    df["language"] = "english"
    # Movies -> episodes = 1 (default), since column doesn't exist
    df["episodes"] = 1
    # Build cast from Star1..Star4
    stars = ["Star1", "Star2", "Star3", "Star4"]
    available_stars = [s for s in stars if s in df.columns]
    if available_stars:
        df["cast"] = df[available_stars].apply(
            lambda row: ", ".join([str(x) for x in row if pd.notna(x)]), axis=1
        )
    else:
        df["cast"] = ""
    df["keywords"] = df["genre"].fillna("").astype(str)
    df["source"] = "imdb"
    if "poster_url" not in df.columns:
        df["poster_url"] = ""
    return df


def load_tmdb(path, min_vote_count=TMDB_MIN_VOTE_COUNT):
    with open(path, "rb") as raw:
        if hashlib.file_digest(raw, "sha256").hexdigest() != SNAPSHOT:
            raise ValueError("TMDB snapshot changed. Review the version and checksum before rebuilding.")
    counts = dict(raw=0, unreleased=0, adult=0, low_votes=0)
    parts = []
    for chunk in pd.read_csv(path, chunksize=50000):
        counts["raw"] += len(chunk)
        released = chunk["status"].fillna("").str.lower().eq("released")
        adult = chunk["adult"].astype(str).str.lower().isin(["true", "1", "yes"])
        votes = pd.to_numeric(chunk["vote_count"], errors="coerce").fillna(0)
        counts["unreleased"] += int((~released).sum())
        counts["adult"] += int((released & adult).sum())
        counts["low_votes"] += int((released & ~adult & (votes < min_vote_count)).sum())
        chunk["vote_count"] = votes
        parts.append(chunk[released & ~adult & (votes >= min_vote_count)].copy())
    df = pd.concat(parts, ignore_index=True)
    df = df.rename(columns={
        "title": "title",
        "genres": "genre",
        "overview": "description",
        "runtime": "duration",
        "vote_average": "rating",
    })

    df["language"] = df.get("spoken_languages", "").fillna("").astype(str)
    language_missing = df["language"].str.strip().eq("")
    df.loc[language_missing, "language"] = df.loc[language_missing, "original_language"].fillna("").astype(str)

    keyword_parts = []
    for col in ["keywords", "tagline", "production_companies"]:
        if col in df.columns:
            keyword_parts.append(df[col].fillna("").astype(str))
    if keyword_parts:
        df["keywords"] = keyword_parts[0]
        for part in keyword_parts[1:]:
            df["keywords"] = df["keywords"] + " " + part
    else:
        df["keywords"] = ""

    df["cast"] = ""
    df["episodes"] = 1
    df["source"] = "tmdb"
    df["poster_url"] = df.get("poster_path", "").fillna("").astype(str).apply(
        lambda path_value: f"{TMDB_POSTER_BASE_URL}{path_value}" if path_value.strip() else ""
    )

    title_series = df["title"].fillna("").astype(str)
    genre_series = df["genre"].fillna("").astype(str)
    description_series = df["description"].fillna("").astype(str)
    keyword_series = df["keywords"].fillna("").astype(str)
    has_signal = (
        title_series.str.strip().ne("")
        & (
            genre_series.str.strip().ne("")
            | description_series.str.strip().ne("")
            | keyword_series.str.strip().ne("")
        )
    )
    counts["missing_signal"] = int((~has_signal).sum())
    df = df[has_signal].copy()
    df = df.sort_values(["vote_count", "rating", "popularity"], ascending=False, na_position="last")
    df.attrs["audit"] = counts
    return df


def load_sources(netflix_path=NETFLIX, imdb_path=IMDB, tmdb_path=TMDB):
    for path in (netflix_path, imdb_path, tmdb_path):
        if not Path(path).is_file():
            raise FileNotFoundError(f"Required input missing: {path}")
    return [load_imdb(imdb_path), load_tmdb(tmdb_path), load_netflix(netflix_path)]


def clean_sources(datasets):
    cols = ["title", "genre", "description", "language", "duration",
            "episodes", "rating", "cast", "keywords", "source", "poster_url"]
    combined = pd.concat([df[cols] for df in datasets], ignore_index=True)

    # Clean text fields
    text_cols = ["title", "genre", "description", "language", "cast", "keywords"]
    for col in text_cols:
        if col in combined.columns:
            combined[col] = combined[col].fillna("").astype(str).apply(clean_text)

    # Override IMDb's default language for known non-English Indian films.
    imdb_override_mask = (combined["source"] == "imdb") & (combined["title"].isin(IMDB_LANGUAGE_OVERRIDES))
    combined.loc[imdb_override_mask, "language"] = combined.loc[imdb_override_mask, "title"].map(IMDB_LANGUAGE_OVERRIDES)

    # Clean numeric fields
    combined["episodes"] = pd.to_numeric(combined["episodes"], errors="coerce").fillna(1).astype(int)
    combined["rating"] = pd.to_numeric(combined["rating"], errors="coerce")

    # Clean duration: keep numeric part if possible
    def extract_minutes(val):
        if pd.isna(val):
            return np.nan
        s = str(val).lower()
        m = re.search(r"(\d+)", s)
        return int(m.group(1)) if m else np.nan

    combined["duration"] = combined["duration"].apply(extract_minutes)

    # Remove rows with missing titles
    combined = combined[combined["title"].str.len() > 0]

    return combined.copy()


def build_catalog(cleaned):
    combined = cleaned.copy()
    def build_features(row):
        parts = [
            row.get("genre", ""),
            row.get("language", ""),
            str(row.get("duration", "")),
            str(row.get("episodes", "")),
            row.get("keywords", ""),
            row.get("description", ""),
            row.get("cast", ""),
        ]
        return " ".join(str(p) for p in parts if p and p != "nan")

    combined["combined_features"] = combined.apply(build_features, axis=1)

    # Drop duplicate titles (prefer keeping first occurrence)
    combined = combined.drop_duplicates(subset=["title"], keep="first")

    if combined.empty or not combined["combined_features"].str.strip().ne("").all():
        raise ValueError("Empty catalog or missing features")
    return combined.reset_index(drop=True)


def preprocess_dataset(netflix_path=NETFLIX, imdb_path=IMDB, output_path=CATALOG, tmdb_path=TMDB):
    combined = build_catalog(clean_sources(load_sources(netflix_path, imdb_path, tmdb_path)))
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    candidate = output.with_suffix(".candidate.csv")
    combined.to_csv(candidate, index=False)
    if output.exists():
        pd.testing.assert_frame_equal(pd.read_csv(output), pd.read_csv(candidate), check_exact=True)
        candidate.unlink()
    else:
        candidate.replace(output)
    return combined


if __name__ == "__main__":
    print(preprocess_dataset()["source"].value_counts())
