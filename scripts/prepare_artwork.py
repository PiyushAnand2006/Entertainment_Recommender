"""Prepare artwork independently of the ranking CSV. Run from the repository root."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import sys
import threading
import random
import time

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from data_preprocessing import CATALOG, IMDB, NETFLIX, TMDB, clean_text, load_tmdb

OUTPUT = ROOT / "data/processed/artwork.json"
worker = threading.local()


class TemporaryFailure(RuntimeError):
    pass


def read_token():
    token = os.getenv("TMDB_READ_TOKEN", "").strip()
    env = ROOT / ".env"
    if not token and env.exists():
        for line in env.read_text(encoding="utf-8-sig").splitlines():
            key, _, value = line.partition("=")
            if key.strip() == "TMDB_READ_TOKEN":
                return value.strip().strip("'\"")
    return token


def fetch(endpoint, token, **params):
    for attempt in range(3):
        client = getattr(worker, "client", requests)
        if client is not requests:
            time.sleep(0.25)
        try:
            response = client.get("https://api.themoviedb.org/3/" + endpoint,
                                    headers={"Authorization": "Bearer " + token},
                                    params=params, timeout=12, allow_redirects=False)
        except requests.RequestException:
            if attempt == 2:
                raise TemporaryFailure("TMDB unavailable.") from None
            time.sleep(2 ** attempt + random.random())
            continue
        if response.status_code == 200:
            return response.json()
        if response.status_code in (401, 403):
            raise RuntimeError("TMDB rejected the read token.")
        if response.status_code != 429 and response.status_code < 500:
            break
        if attempt < 2:
            time.sleep(max(2 ** attempt, int(response.headers.get("Retry-After", 0))))
    raise TemporaryFailure(f"TMDB returned HTTP {response.status_code}.")


def image_path(value):
    return value if isinstance(value, str) and re.fullmatch(r"/[\w-]+\.(jpg|png|webp)", value) else ""


def lookup(title, year, minutes, token):
    tv = minutes is None
    kind = "tv" if tv else "movie"
    date = "first_air_date" if tv else "release_date"
    year_key = "first_air_date_year" if tv else "primary_release_year"
    result = fetch("search/" + kind, token, query=title, **{year_key: year})
    matches = [r for r in result["results"] if not r.get("adult")
               and clean_text(r.get("name" if tv else "title")) == clean_text(title)
               and (r.get(date) or "")[:4] == year]
    if len(matches) != 1 or result.get("total_pages", 1) > 1:
        return None, "ambiguous" if matches else "missing"
    hit = matches[0]
    media_id = int(hit["id"])
    if not tv:
        runtime = fetch(f"movie/{media_id}", token).get("runtime")
        if not runtime or abs(runtime - minutes) > 5:
            return None, "ambiguous"
    path = image_path(hit.get("poster_path"))
    if not path:
        return None, "missing"
    return {"type": kind, "id": media_id, "poster": path}, "api"


def main():
    token = read_token()
    previous = json.loads(OUTPUT.read_text(encoding="utf8"))["matches"] if OUTPUT.exists() else {}
    catalog = pd.read_csv(CATALOG).set_index("title")
    movies = load_tmdb(TMDB)
    local = defaultdict(list)
    featured = []
    for film in movies.itertuples():
        title = clean_text(film.title)
        year = str(film.release_date)[:4]
        poster = image_path(film.poster_path)
        if not poster or not year.isdigit():
            continue
        if pd.notna(film.duration):
            for alias in {title, clean_text(film.original_title)}:
                if alias in catalog.index and catalog.at[alias, "source"] == "imdb":
                    local[alias, year].append((film.duration, int(film.id), poster))
        if title not in catalog.index:
            continue
        row = catalog.loc[title]
        if (row.source == "tmdb" and row.poster_url == film.poster_url
                and film.vote_count >= 1000 and film.rating >= 7.5
                and image_path(film.backdrop_path) and pd.notna(film.description)
                and pd.notna(film.genre) and pd.notna(film.duration) and film.duration > 0):
            featured.append(dict(title=title, name=film.title, year=year, id=int(film.id),
                                 genre=film.genre.split(",")[0].strip(), backdrop=film.backdrop_path,
                                 overview=film.description.strip()))
    matches, counts, pending = {}, Counter(), []
    for source, path, name_col, date_col in [
            ("imdb", IMDB, "Series_Title", "Released_Year"),
            ("netflix", NETFLIX, "Title", "Premiere")]:
        seen = set()
        for record in pd.read_excel(path).to_dict("records"):
            name = record[name_col]
            title = clean_text(name)
            if title in seen or title not in catalog.index or catalog.at[title, "source"] != source:
                continue
            seen.add(title)
            key = source + ":" + title
            year = str(record[date_col])[:4]
            minutes = catalog.at[title, "duration"] if source == "imdb" else None
            options = [(i, p) for length, i, p in local[title, year] if abs(length - minutes) <= 5]
            match = previous.get(key)
            status = "cached"
            if len(options) == 1:
                media_id, poster = options[0]
                match = dict(type="movie", id=media_id, poster=poster)
                status = "local"
            elif not match:
                status = "ambiguous" if options else "missing"
                if token and year.isdigit() and (minutes is None or pd.notna(minutes)):
                    pending.append((key, name, year, minutes))
                    continue
            if match:
                matches[key] = match
            counts[source, status] += 1

    def resolve(entry):
        key, name, year, minutes = entry
        if not hasattr(worker, "client"):
            worker.client = requests.Session()
        try:
            return lookup(name, year, minutes, token)
        except TemporaryFailure:
            return None, "unavailable"

    with ThreadPoolExecutor(max_workers=5) as pool:
        for attempt in range(2):
            retry = []
            for i, (entry, result) in enumerate(zip(pending, pool.map(resolve, pending)), 1):
                match, status = result
                key = entry[0]
                if status == "unavailable" and not attempt:
                    retry.append(entry)
                else:
                    if match:
                        matches[key] = match
                    counts[key.split(":", 1)[0], status] += 1
                if i % 50 == 0:
                    print(f"Checked {i}/{len(pending)} titles, {len(retry)} to retry", flush=True)
            if not retry:
                break
            if len(retry) == len(pending):
                raise TemporaryFailure("TMDB unavailable. Previous artwork preserved.")
            pending = retry
    if not featured:
        raise ValueError("No eligible backdrops. Previous artwork preserved.")
    tmp = OUTPUT.with_suffix(".tmp")
    tmp.write_text(json.dumps(dict(matches=matches, featured=featured), ensure_ascii=False,
                              allow_nan=False, indent=2), encoding="utf8")
    tmp.replace(OUTPUT)
    print("Featured candidates:", len(featured), dict(counts))
    if not token:
        print("No TMDB_READ_TOKEN. Used local and cached matches only.")


if __name__ == "__main__":
    main()
