# 🎬 Smart Entertainment Recommendation System

[![Live Demo](https://img.shields.io/badge/🚀_Live_Demo-GitHub_Pages-00F2FE?style=for-the-badge&logo=github)](https://piyushanand2006.github.io/Entertainment_Recommender/)

Find related films and shows by title or browse the catalog by genre, language, rating and source. The screenshots below illustrate the interface. The public demo reflects the last deployment.

## Run locally

Use Python 3.12 (tested on 3.12.10). Run commands from the repository root. On Windows, activate the environment with `.venv\Scripts\Activate.ps1`. On macOS or Linux use `source .venv/bin/activate`.

```sh
python -m venv .venv
# Activate the environment before installing packages.
python -m pip install -r requirements-dev.txt
python -m streamlit run app.py
```

Open http://localhost:8501 on the same machine. Streamlit embeds Flask on port 8502. For the app alone, install `requirements.txt` and use the packaged catalog. Stop Streamlit before rebuilding.

## Reproduce the dataset

A full rebuild requires all three inputs. Keep the tracked `NetflixOriginals.xlsx` and `imdb_top_1000.xlsx` at the repository root. Download [TMDB version 937 from Kaggle](https://www.kaggle.com/datasets/asaniczka/tmdb-movies-dataset-2023-930k-movies/versions/937) or use the [versioned CSV endpoint](https://api.kaggle.com/v1/datasets/download/asaniczka/tmdb-movies-dataset-2023-930k-movies/TMDB_movie_dataset_v11.csv?datasetVersionNumber=937). Extract the file if necessary and place it at `data/raw/TMDB_movie_dataset_v11.csv`. Git ignores this directory.

The May 15, 2026 snapshot contains 1,424,191 rows and 631,011,570 bytes. Its SHA-256 is `6dd72eae8e3ecef9c6663a779a098f9b76477f7512f7a569b8f45afd32b39b6b`. The daily export changes. The loader rejects a different checksum. Review the source and revalidate the baseline before intentionally switching versions.

| Notebook | What to inspect |
| --- | --- |
| [01 · Data cleaning](notebooks/01_data_cleaning.ipynb) | Missing fields, duplicates, exclusions, normalization and duration outliers |
| [02 · Data processing](notebooks/02_data_processing.ipynb) | Source priority, feature construction, collision examples and catalog reconciliation |
| [03 · Model training](notebooks/03_model_training.ipynb) | Fitted terms, scored examples, cutoff tradeoffs and ranking evaluation |

Run the notebooks in order using the environment above. Each starts with a clean kernel. The third can run independently with the packaged CSV. To rerun all outputs from the command line, use

```sh
python -m nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=600 notebooks/*.ipynb
```

For the equivalent script workflow and regression checks, run

```sh
python src/data_preprocessing.py
python src/evaluation.py
python -m unittest discover -s tests -v
python scripts/export_gh_pages.py
python -m http.server 8000 --bind 127.0.0.1 --directory docs
```

The preprocessing script writes a new `data/processed/entertainment_data.csv` when absent. When a baseline exists, it compares the rebuilt values column by column. Differences stop the run and leave a candidate CSV for review. TMDB contributes 11,784 rows after screening for release status, adult content, at least 200 votes and metadata. Deduplication prioritizes IMDb, TMDB and then Netflix. The final 11,899 titles include 999 IMDb, 10,565 TMDB and 335 Netflix entries. Normalized titles can conflate remakes. IMDb languages include inferred defaults and Netflix lacks cast and description fields.

## Ranking and evaluation

The server fits scikit-learn TF-IDF on first use, using up to 5,000 features, English stop words and unit-length rows. It combines genres, language, duration, episode count, keywords, description and cast. The dot product gives cosine similarity. The legacy pickle files are unused. Select an exact catalog title from autocomplete. The engine excludes that title, applies metadata filters, rejects scores below 0.23 and breaks ties by catalog order before limiting results. Browsing ranks by rating instead.

The cutoff kept three Toy Story sequels and removed two horror matches in a small qualitative review. It also excluded some useful matches. Treat percentages as text similarity, not a probability of enjoyment.

| Fixed sample of 200 titles, seed 42 | K = 5 | K = 10 |
| --- | ---: | ---: |
| Precision | 0.5030 | 0.3685 |
| NDCG | 0.5412 | 0.4341 |
| Mean recommendations | 3.005 | 4.390 |

162 queries returned at least one match, 38 returned none and zero failed. Precision divides by K even for short lists. NDCG compares against all possible genre hits in the catalog excluding the query. Genre overlap is a proxy that also appears in the inputs. These results cannot measure viewer satisfaction.

## Daily spotlight and posters

The home page uses `data/home.json` (about 190 KB). Flask serves the same payload at `/api/home`. The browser uses the UTC day to select five films from 291 candidates, prioritizing distinct genres. The next home visit after midnight UTC refreshes the selection. Films need a rating of at least 7.5, 1,000 votes, an overview, runtime and a backdrop. Broken images are skipped. Previous, next and pause controls work independently of the eight-second timer. Reduced motion disables autoplay.

The bundled artwork file works without credentials. To refresh it, install the development requirements and supply the three raw datasets described above. To fill remaining gaps, set `TMDB_READ_TOKEN` in your local environment or put a single `TMDB_READ_TOKEN=...` line in the ignored project-root `.env` file. Use the **API Read Access Token** from [TMDB settings](https://www.themoviedb.org/settings/api). Never put the token in notebooks, exported JSON, JavaScript or commits.

```sh
python scripts/prepare_artwork.py
python scripts/export_gh_pages.py
python -m unittest discover -s tests -v
node --test tests/home.test.js
```

Use Node 18 or later for the last check. Restart Streamlit after updating the artwork. Without a token the preparation script uses the local snapshot and previously resolved matches. If TMDB rejects the token or remains unavailable after retries, the script stops before replacing the last good artwork file. Fix the token or retry later. Only run the export after successful preparation.

The bundled artwork refresh matched 822 IMDb films locally using normalized titles or original titles, release year and runtime within five minutes. TMDB search added 26 film posters and 307 of the 335 Netflix series posters. The other 151 IMDb entries request a 500 px version from the original host and retry the thumbnail on failure. The 28 unmatched Netflix titles keep title-based fallbacks. All 10,565 TMDB titles already have poster URLs. The Netflix originals row requires at least six available posters. These counts describe matched paths, not guaranteed CDN availability.

On later runs, confirmed matches are reused. The script reports ambiguous or missing matches separately and retries temporary failures. If some requests remain unavailable, rerun preparation to fill those gaps. Missing or expired credentials do not prevent the website from displaying saved artwork.

Artwork metadata lives in `data/processed/artwork.json` separately from the ranking CSV. The browser requests responsive poster sizes and widescreen backdrops from image hosts. TMDB attribution appears in Credits.

## Static build

Edit the files under `src/static/` and rerun the export. It synchronizes HTML, CSS, JavaScript and JSON at the root, in `public/` and in `docs/`. The full catalog with sparse TF-IDF rows loads when visitors enter the recommendation dashboard. Publish matching files together. Exporting only updates local files.

Compare http://127.0.0.1:8000 with Streamlit. Check the same day's films, pause, More info, Find similar, and fallback behavior with image requests blocked. Try Toy Story with all sources and then Netflix only, Narcos with Netflix, and Inception with IMDb. Check the order, displayed scores and empty state.

## Homepage preview

![Cinematic homepage](assets/cinematic-home.jpg)

[Mobile preview](assets/cinematic-mobile.jpg)
