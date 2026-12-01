from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import db
from .cover_cache import (
    CoverIndexEntry,
    default_index_path,
    find_cached_cover_entry_for_title,
    find_or_fetch_cover_entry_for_title,
)
from .providers import MetadataProvider, get_provider


@dataclass
class LibraryArtBackfillResult:
    checked: int = 0
    updated: int = 0
    skipped_existing: int = 0
    missed: list[str] = field(default_factory=list)


def _metadata(row: Any) -> dict[str, Any]:
    try:
        raw = row["metadata_json"]
    except (KeyError, IndexError, TypeError):
        raw = ""
    try:
        data = json.loads(raw or "{}")
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _has_cover(row: Any) -> bool:
    metadata = _metadata(row)
    return bool(row["cover_url"] or metadata.get("cover_path") or metadata.get("cover_index_path"))


def _apply_entry(conn: Any, *, row: Any, entry: CoverIndexEntry) -> None:
    metadata = _metadata(row)
    metadata["cover_path"] = str(entry.cover_path)
    db.update_game_metadata(
        conn,
        game_id=int(row["game_id"]),
        title=row["title"],
        platform=row["platform"],
        release_date=entry.release_date or row["release_date"],
        developer=entry.developer or row["developer"],
        publisher=entry.publisher or row["publisher"],
        description=entry.description or row["description"],
        cover_url=entry.cover_url or row["cover_url"],
    )
    db.update_game_metadata_json(
        conn,
        game_id=int(row["game_id"]),
        metadata_json=json.dumps(metadata, ensure_ascii=True),
    )


def backfill_library_art(
    *,
    db_path: Path,
    provider_name: str = "igdb",
    provider: MetadataProvider | None = None,
    fetch_missing: bool = True,
) -> LibraryArtBackfillResult:
    db.init_db(db_path)
    result = LibraryArtBackfillResult()
    provider_instance = provider
    if fetch_missing and provider_instance is None:
        provider_instance = get_provider(provider_name)

    seen_game_ids: set[int] = set()
    with db.connect(db_path) as conn:
        rows = [dict(row) for row in db.list_collection(conn)]
        for row in rows:
            game_id = int(row["game_id"])
            if game_id in seen_game_ids:
                continue
            seen_game_ids.add(game_id)
            if _has_cover(row):
                result.skipped_existing += 1
                continue
            result.checked += 1
            entry = find_cached_cover_entry_for_title(
                provider=provider_name,
                title=row["title"],
                platform=row["platform"],
            )
            if not entry and fetch_missing and provider_instance is not None:
                entry = find_or_fetch_cover_entry_for_title(
                    provider=provider_instance,
                    platform=row["platform"],
                    title=row["title"],
                    index_path=default_index_path(provider_name, row["platform"]),
                )
            if not entry:
                result.missed.append(row["title"])
                continue
            _apply_entry(conn, row=row, entry=entry)
            result.updated += 1
    return result
