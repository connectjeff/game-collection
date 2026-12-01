from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from game_collection.cover_cache import (
    CoverIndexEntry,
    download_cover,
    find_cached_cover_entry_for_title,
    read_cover_index,
    write_cover_index,
)


class CoverCacheTests(unittest.TestCase):
    def test_cover_index_round_trips_metadata_for_display(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            index_path = Path(tmp) / "index.csv"
            cover_path = Path(tmp) / "covers" / "123.jpg"

            write_cover_index(
                index_path,
                [
                    CoverIndexEntry(
                        provider="igdb",
                        provider_game_id="123",
                        title="Example Game",
                        platform="PlayStation 5",
                        release_date="2026-01-01",
                        developer="Example Developer",
                        publisher="Example Publisher",
                        description="Example description",
                        cover_url="https://example.test/cover.jpg",
                        cover_path=cover_path,
                    )
                ],
            )

            entries = read_cover_index(index_path)

        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].title, "Example Game")
        self.assertEqual(entries[0].cover_path, cover_path)

    def test_finds_cached_cover_for_canonical_edition_title(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            index_path = root / "igdb" / "xbox-one" / "index.csv"
            cover_path = index_path.parent / "covers" / "103329.jpg"
            cover_path.parent.mkdir(parents=True)
            cover_path.write_bytes(b"fake")
            write_cover_index(
                index_path,
                [
                    CoverIndexEntry(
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
                ],
            )

            entry = find_cached_cover_entry_for_title(
                provider="igdb",
                title="Control Ultimate Edition",
                platform="Xbox One",
                root=root,
            )

        self.assertIsNotNone(entry)
        assert entry is not None
        self.assertEqual(entry.provider_game_id, "103329")

    def test_download_cover_rejects_file_urls(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "cover.jpg"

            self.assertFalse(download_cover("file:///etc/passwd", out_path))
            self.assertFalse(out_path.exists())


if __name__ == "__main__":
    unittest.main()
