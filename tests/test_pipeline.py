import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import evaluation
from api_server import app, clean_title
from data_preprocessing import build_catalog, preprocess_dataset
from recommendation_engine import recommend, MIN_SCORE


class PipelineTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "catalog.csv"

    def test_required_input_protects_catalog(self):
        self.path.write_text("original")
        with self.assertRaises(FileNotFoundError):
            preprocess_dataset(output_path=self.path, tmdb_path=self.path.with_name("missing.csv"))
        self.assertEqual(self.path.read_text(), "original")

    def test_identity_dedup_keeps_remakes_distinct(self):
        rows = pd.DataFrame({
            "title": ["dune", "dune", "dune"],
            "genre": ["sci fi"] * 3,
            "description": ["story"] * 3,
            "language": ["english"] * 3,
            "duration": [120] * 3,
            "episodes": [1] * 3,
            "rating": [7.0] * 3,
            "cast": [""] * 3,
            "keywords": ["space"] * 3,
            "source": ["tmdb"] * 3,
            "poster_url": [""] * 3,
            "tmdb_id": ["1", "2", "2"],
            "imdb_id": ["tt1", "tt2", "tt2"],
            "release_year": [1984, 2025, 2025],
            "recent_low_vote": [False, True, True],
        })
        catalog = build_catalog(rows)
        self.assertEqual(catalog.title.tolist(), ["dune", "dune (2025)"])

    def test_ties_filters_zero_vectors_and_self(self):
        pd.DataFrame({
            "title": [f"alpha{i}" for i in range(34)],
            "source": ["imdb"] * 32 + ["tmdb", "tmdb"],
            "genre": ["ocean"] * 33 + ["the"],
            "keywords": [""] * 34,
            "cast": [""] * 34,
            "description": [""] * 34,
            "language": [""] * 34,
            "combined_features": ["ocean"] * 33 + ["the"],
        }).to_csv(self.path, index=False)
        def query(title, **filters):
            return [r["title"] for r in recommend(title, 2, self.path, **filters)]
        self.assertEqual(query("alpha0"), ["alpha1", "alpha2"])
        self.assertEqual(query("alpha0", source="tmdb"), ["alpha32"])
        self.assertEqual(query("alpha33"), [])
        self.assertEqual(query("unknown"), [])

    def test_short_ranking(self):
        genres = {str(i): {"drama"} for i in range(6)}
        with patch.object(evaluation, "recommend", return_value=[{"title": "1"}]):
            metrics = evaluation.query_metrics("0", [5], genres, None)
        self.assertAlmostEqual(metrics["NDCG@5"], 0.33916, places=4)
        self.assertEqual(metrics["Precision@5"], 0.2)

    def test_failure_count(self):
        with patch.object(evaluation, "catalog_genres", return_value={"a": set(), "b": set()}), \
             patch.object(evaluation, "recommend", side_effect=[ValueError("bad row"), []]):
            metrics, titles = evaluation.evaluate_system()
        self.assertEqual(metrics["errors"], {"a": "bad row"})
        self.assertEqual(titles, ["b"])
        self.assertEqual(metrics["empty"], 1)

    def test_api_matches_engine(self):
        client = app.test_client()
        for title, filters in [("Toy Story", {}), ("Narcos", {"source":"netflix"}),
                               ("Inception", {"language":"english", "rating":8}),
                               ("Toy Story", {"rating":10})]:
            expected = recommend(title, 10, **filters)
            response = client.get("/api/recommend", query_string=dict(title=title, **filters))
            actual = response.get_json()["recommendations"]
            self.assertEqual([(clean_title(r["title"]), r["similarity_score"], r["match_reason"]) for r in expected],
                             [(r["title"], r["similarity_score"], r["match_reason"]) for r in actual])
            self.assertTrue(all(r["similarity_score"] >= MIN_SCORE for r in actual))
            self.assertTrue(all(0 <= r["similarity_score"] <= 1 for r in actual))
            self.assertTrue(all(r["match_reason"] for r in actual))
        self.assertEqual(client.get("/api/recommend?rating=nan").status_code, 400)
