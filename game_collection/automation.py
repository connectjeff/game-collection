from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from . import db


@dataclass(frozen=True)
class DuplicateAcceptedRow:
    title: str
    platform: str | None
    acquisition_status: str
    play_status: str


def _metadata_identity(row: dict[str, str]) -> tuple[str, str] | None:
    provider_game_id = (row.get("provider_game_id") or "").strip()
    if provider_game_id:
        provider = (row.get("provider") or row.get("source_provider") or "barcode").strip()
        return (provider, provider_game_id) if provider else None

    source_id = (row.get("source_id") or row.get("barcode") or "").strip()
    if not source_id:
        return None
    provider = (row.get("source_provider") or row.get("provider") or "barcode").strip()
    return (provider, source_id) if provider else None


def _cover_path_from_notes(notes: str | None) -> str:
    text = notes or ""
    marker = "cover_path="
    if marker in text:
        return text.split(marker, 1)[1].split(";", 1)[0].strip()
    try:
        raw = json.loads(text)
    except (TypeError, ValueError):
        return ""
    return str(raw.get("cover_index_path") or raw.get("cover_path") or "")


def _review_metadata(row: dict[str, str]) -> str:
    cover_path = _cover_path_from_notes(row.get("notes"))
    metadata = {"review_notes": row.get("notes")}
    if cover_path:
        metadata["cover_path"] = cover_path
    return json.dumps(metadata, ensure_ascii=True)


def import_accepted_rows(
    *,
    db_path: Path,
    rows: list[dict[str, str]],
    status: str,
    played: str,
    skip_existing: bool,
) -> tuple[int, int]:
    db.init_db(db_path)
    imported = 0
    skipped_existing = 0
    conn = db.connect(db_path)
    try:
        for row in rows:
            if row.get("decision") != "accept":
                continue
            identity = _metadata_identity(row)
            if identity is None:
                continue
            provider, provider_game_id = identity
            game_id = db.upsert_game(
                conn,
                provider=provider,
                provider_game_id=provider_game_id,
                title=row.get("matched_title") or row["candidate_title"],
                platform=row.get("platform") or None,
                release_date=row.get("release_date") or None,
                developer=row.get("developer") or None,
                publisher=row.get("publisher") or None,
                description=row.get("description") or None,
                cover_url=row.get("cover_url") or None,
                metadata_json=_review_metadata(row),
            )
            title = row.get("matched_title") or row["candidate_title"]
            existing_title = db.find_collection_item_by_title(
                conn,
                title=title,
                platform=row.get("platform") or None,
            )
            if skip_existing and (db.has_collection_item(conn, game_id=game_id) or existing_title):
                skipped_existing += 1
                continue
            row_status = row.get("acquisition_status") if row.get("acquisition_status") in {"owned", "would_sell", "sold", "loaned", "wishlist"} else status
            db.add_collection_item(conn, game_id=game_id, acquisition_status=row_status)
            db.add_playthrough(conn, game_id=game_id, play_status=row.get("play_status") or played)
            imported += 1
        conn.commit()
    finally:
        conn.close()
    return imported, skipped_existing


def find_duplicate_accepted_rows(*, db_path: Path, rows: list[dict[str, str]]) -> list[DuplicateAcceptedRow]:
    db.init_db(db_path)
    duplicates: list[DuplicateAcceptedRow] = []
    conn = db.connect(db_path)
    try:
        for row in rows:
            if row.get("decision") != "accept":
                continue
            title = (row.get("matched_title") or row.get("candidate_title") or "").strip()
            if not title:
                continue
            existing = db.find_collection_item_by_title(
                conn,
                title=title,
                platform=row.get("platform") or None,
            )
            if existing:
                duplicates.append(
                    DuplicateAcceptedRow(
                        title=str(existing["title"]),
                        platform=existing["platform"],
                        acquisition_status=str(existing["acquisition_status"]),
                        play_status=str(existing["latest_play_status"]),
                    )
                )
    finally:
        conn.close()
    return duplicates
