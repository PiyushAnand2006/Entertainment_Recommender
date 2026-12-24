import json
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from scripts import prepare_artwork as art
from api_server import app


class ArtworkTests(unittest.TestCase):
    @patch.object(art, "fetch")
    def test_same_title_other_year_and_ambiguous_tv(self, fetch):
        hit = dict(name="Example", first_air_date="2019-04-01", id=17, poster_path="/tv.jpg")
        other = dict(hit, first_air_date="1991-04-01", id=99)
        fetch.return_value = {"results": [other, hit]}
        match, status = art.lookup("Example", "2019", None, "dummy")
        self.assertEqual((match["type"], match["id"], status), ("tv", 17, "api"))
        self.assertEqual(fetch.call_args.args[0], "search/tv")
        fetch.return_value = {"results": [hit, dict(hit, id=88)]}
        self.assertEqual(art.lookup("Example", "2019", None, "dummy"), (None, "ambiguous"))

    @patch.object(art, "fetch")
    def test_wrong_runtime(self, fetch):
        hit = dict(title="Example", release_date="2019-04-01", id=17, poster_path="/film.jpg")
        fetch.side_effect = [{"results": [hit]}, {"runtime": 140}]
        self.assertEqual(art.lookup("Example", "2019", 90, "dummy"), (None, "ambiguous"))
        self.assertFalse(art.image_path("https://example.com/bad.jpg"))

    @patch.object(art.time, "sleep")
    @patch.object(art.requests, "get")
    def test_outage_and_auth(self, get, sleep):
        get.return_value = Mock(status_code=503, headers={})
        with self.assertRaises(RuntimeError):
            art.fetch("search/movie", "dummy")
        self.assertEqual(get.call_count, 3)
        get.return_value = Mock(status_code=401)
        with self.assertRaisesRegex(RuntimeError, "rejected"):
            art.fetch("search/movie", "dummy")
        self.assertEqual(get.call_count, 4)

    def test_home_export_and_api(self):
        root = Path(__file__).resolve().parents[1]
        with app.test_client().get("/api/home") as response:
            payload = response.get_data()
        for folder in ("public", "docs"):
            self.assertEqual(payload, (root / folder / "data/home.json").read_bytes())
        home = json.loads(payload)
        self.assertGreaterEqual(len(home["featured"]), 5)
        self.assertNotIn(b'"weights"', payload)
        titles = [item["title"] for shelf in home["collections"].values() for item in shelf]
        self.assertEqual(len(titles), len(set(titles)))
        self.assertTrue(all(art.image_path(f["backdrop"]) for f in home["featured"]))


    def test_netflix_artwork_consistency(self):
        root = Path(__file__).resolve().parents[1]
        rows = json.loads((root / 'data/home.json').read_text())['collections']
        matches = json.loads(art.OUTPUT.read_text(encoding='utf8'))['matches']
        tv = {key: item for key, item in matches.items() if key.startswith('netflix:')}
        if len(tv) < 6:
            self.assertNotIn('Netflix originals', rows)
            return
        self.assertGreaterEqual(len(rows['Netflix originals']), 6)
        for item in rows['Netflix originals']:
            match = tv['netflix:' + item['title'].lower()]
            self.assertEqual(match['type'], 'tv')
            self.assertEqual(item['poster_path'], match['poster'])
