from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from game_collection import db
from game_collection.cover_cache import CoverIndexEntry
from game_collection.library_art import backfill_library_art


class LibraryArtBackfillTests(unittest.TestCase):
    def test_backfill_uses_cached_cover_entry_for_missing_art(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "collection.sqlite3"
            cover_path = Path(tmp) / "covers" / "103329.jpg"
            cover_path.parent.mkdir()
            cover_path.write_bytes(b"fake")
            db.init_db(db_path)
            with db.connect(db_path) as conn:
                game_id = db.upsert_game(
                    conn,
                    provider="pricecharting-public",
                    provider_game_id="control",
                    title="Control Ultimate Edition",
                    platform="Xbox One",
                )
                db.add_collection_item(conn, game_id=game_id)
            entry = CoverIndexEntry(
                provider="igdb",
                provider_game_id="103329",
                title="Control",
                platform="Xbox One",
                release_date="2019-08-27",
                developer="Remedy Entertainment",
                publisher="505 Games",
                description="Supernatural action adventure.",
                cover_url="https://example.test/control.jpg",
                cover_path=cover_path,
            )

            with patch("game_collection.library_art.find_cached_cover_entry_for_title", return_value=entry):
                result = backfill_library_art(db_path=db_path, fetch_missing=False)

            with db.connect(db_path) as conn:
                row = db.get_game_detail(conn, game_id=game_id)

        self.assertEqual(result.checked, 1)
        self.assertEqual(result.updated, 1)
        self.assertEqual(result.skipped_existing, 0)
        self.assertEqual(row["title"], "Control Ultimate Edition")
        self.assertEqual(row["platform"], "Xbox One")
        self.assertEqual(row["cover_url"], "https://example.test/control.jpg")
        self.assertEqual(json.loads(row["metadata_json"])["cover_path"], str(cover_path))

    def test_backfill_skips_games_that_already_have_art(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "collection.sqlite3"
            db.init_db(db_path)
            with db.connect(db_path) as conn:
                game_id = db.upsert_game(
                    conn,
                    provider="igdb",
                    provider_game_id="7351",
                    title="Doom",
                    platform="Xbox One",
                    cover_url="https://example.test/doom.jpg",
                )
                db.add_collection_item(conn, game_id=game_id)

            result = backfill_library_art(db_path=db_path, fetch_missing=False)

        self.assertEqual(result.checked, 0)
        self.assertEqual(result.updated, 0)
        self.assertEqual(result.skipped_existing, 1)


if __name__ == "__main__":
    unittest.main()
