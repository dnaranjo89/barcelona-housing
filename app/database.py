from __future__ import annotations

import builtins
import hashlib
import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse

from app.models import (
    ListingInput,
    OpportunityAnalysis,
    StoredListing,
)
from app.valuation import (
    AdjustedValuation,
    ValuationEdits,
    apply_edits,
    manual_overrides,
    valuation_for_listing,
)


def connect(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(path, timeout=15)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    return connection


def initialize_schema(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with connect(path) as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS import_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                source_name TEXT NOT NULL,
                imported_count INTEGER NOT NULL DEFAULT 0,
                created_count INTEGER NOT NULL DEFAULT 0,
                updated_count INTEGER NOT NULL DEFAULT 0,
                error TEXT
            );

            CREATE TABLE IF NOT EXISTS listings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fingerprint TEXT NOT NULL UNIQUE,
                source_url TEXT,
                title TEXT NOT NULL,
                listing_json TEXT NOT NULL,
                analysis_json TEXT NOT NULL,
                score INTEGER NOT NULL,
                confidence INTEGER NOT NULL,
                first_seen_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                import_run_id INTEGER NOT NULL REFERENCES import_runs(id)
            );

            CREATE INDEX IF NOT EXISTS listings_score_idx
            ON listings(score DESC, confidence DESC);

            CREATE TABLE IF NOT EXISTS listing_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                listing_id INTEGER NOT NULL REFERENCES listings(id) ON DELETE CASCADE,
                import_run_id INTEGER NOT NULL REFERENCES import_runs(id),
                captured_at TEXT NOT NULL,
                listing_json TEXT NOT NULL,
                analysis_json TEXT NOT NULL
            );
            """
        )


def listing_fingerprint(listing: ListingInput) -> str:
    if listing.external_id:
        namespace = (
            urlparse(listing.source_url).netloc.lower()
            if listing.source_url
            else "manual"
        )
        value = f"{namespace}|{listing.external_id.strip().lower()}"
    elif listing.source_url:
        parsed = urlparse(listing.source_url)
        value = f"{parsed.netloc.lower()}|{parsed.path.rstrip('/')}"
    else:
        # Without a stable source identifier, include the complete commercial
        # identity. A price change becomes a new row rather than overwriting a
        # potentially unrelated address-less listing.
        value = "|".join(
            [
                listing.title.strip().lower(),
                (listing.address or "").strip().lower(),
                (listing.neighborhood or "").strip().lower(),
                f"{listing.built_area_m2:.2f}",
                f"{listing.price:.2f}",
            ]
        )
    return hashlib.sha256(value.encode()).hexdigest()


class HousingRepository:
    def __init__(self, path: Path) -> None:
        self.path = path

    def initialize(self) -> None:
        initialize_schema(self.path)

    def start_import(self, source_name: str) -> int:
        with connect(self.path) as connection:
            cursor = connection.execute(
                "INSERT INTO import_runs(created_at, source_name) VALUES (?, ?)",
                (datetime.now(UTC).isoformat(), source_name),
            )
            if cursor.lastrowid is None:
                raise RuntimeError("SQLite did not return an import run ID")
            return cursor.lastrowid

    def fail_import(self, run_id: int, error: str) -> None:
        with connect(self.path) as connection:
            connection.execute(
                "UPDATE import_runs SET error = ? WHERE id = ?",
                (error[:2000], run_id),
            )

    def finish_import(
        self, run_id: int, imported: int, created: int, updated: int
    ) -> None:
        with connect(self.path) as connection:
            connection.execute(
                """
                UPDATE import_runs
                SET imported_count = ?, created_count = ?, updated_count = ?
                WHERE id = ?
                """,
                (imported, created, updated, run_id),
            )

    def upsert(
        self,
        run_id: int,
        listing: ListingInput,
        analysis: OpportunityAnalysis,
    ) -> tuple[StoredListing, bool]:
        stored, created = self.upsert_many(run_id, [(listing, analysis)])
        return stored[0], bool(created)

    def upsert_many(
        self,
        run_id: int,
        items: builtins.list[tuple[ListingInput, OpportunityAnalysis]],
    ) -> tuple[builtins.list[StoredListing], int]:
        now = datetime.now(UTC)
        stored: builtins.list[StoredListing] = []
        created_count = 0
        with connect(self.path) as connection:
            connection.execute("BEGIN IMMEDIATE")
            for listing, analysis in items:
                fingerprint = listing_fingerprint(listing)
                listing_json = listing.model_dump_json()
                row = connection.execute(
                    "SELECT id, first_seen_at, analysis_json FROM listings WHERE fingerprint = ?",
                    (fingerprint,),
                ).fetchone()
                previous = (
                    OpportunityAnalysis.model_validate_json(row["analysis_json"])
                    if row is not None else None
                )
                valuation = valuation_for_listing(
                    listing, analysis, manual_overrides(previous.valuation if previous else None)
                )
                analysis = analysis.model_copy(update={"valuation": valuation})
                analysis_json = analysis.model_dump_json()
                created = row is None
                created_count += int(created)
                if created:
                    cursor = connection.execute(
                        """
                        INSERT INTO listings(
                            fingerprint, source_url, title, listing_json, analysis_json,
                            score, confidence, first_seen_at, updated_at, import_run_id
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            fingerprint,
                            listing.source_url,
                            listing.title,
                            listing_json,
                            analysis_json,
                            analysis.opportunity_score,
                            analysis.confidence,
                            now.isoformat(),
                            now.isoformat(),
                            run_id,
                        ),
                    )
                    if cursor.lastrowid is None:
                        raise RuntimeError("SQLite did not return a listing ID")
                    listing_id = cursor.lastrowid
                    first_seen = now
                else:
                    listing_id = row["id"]
                    first_seen = datetime.fromisoformat(row["first_seen_at"])
                    connection.execute(
                        """
                        UPDATE listings
                        SET source_url = ?, title = ?, listing_json = ?, analysis_json = ?,
                            score = ?, confidence = ?, updated_at = ?, import_run_id = ?
                        WHERE id = ?
                        """,
                        (
                            listing.source_url,
                            listing.title,
                            listing_json,
                            analysis_json,
                            analysis.opportunity_score,
                            analysis.confidence,
                            now.isoformat(),
                            run_id,
                            listing_id,
                        ),
                    )
                connection.execute(
                    """
                    INSERT INTO listing_snapshots(
                        listing_id, import_run_id, captured_at, listing_json, analysis_json
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (listing_id, run_id, now.isoformat(), listing_json, analysis_json),
                )
                stored.append(
                    StoredListing(
                        id=listing_id,
                        fingerprint=fingerprint,
                        listing=listing,
                        analysis=analysis,
                        first_seen_at=first_seen,
                        updated_at=now,
                        import_run_id=run_id,
                    )
                )
        return stored, created_count

    def edit_valuation(
        self, listing_id: int, edits: ValuationEdits, *, persist: bool
    ) -> AdjustedValuation | None:
        with connect(self.path) as connection:
            if persist:
                connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM listings WHERE id = ?", (listing_id,)
            ).fetchone()
            if row is None:
                return None
            item = self._from_row(row)
            overrides = apply_edits(manual_overrides(item.analysis.valuation), edits)
            valuation = valuation_for_listing(item.listing, item.analysis, overrides)
            if persist and edits.changes:
                now = datetime.now(UTC).isoformat()
                analysis = item.analysis.model_copy(update={"valuation": valuation})
                connection.execute(
                    "UPDATE listings SET analysis_json = ?, updated_at = ? WHERE id = ?",
                    (analysis.model_dump_json(), now, listing_id),
                )
                connection.execute(
                    """
                    INSERT INTO listing_snapshots(
                        listing_id, import_run_id, captured_at, listing_json, analysis_json
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        listing_id, item.import_run_id, now,
                        item.listing.model_dump_json(), analysis.model_dump_json(),
                    ),
                )
        return valuation

    @staticmethod
    def _from_row(row: sqlite3.Row) -> StoredListing:
        return StoredListing(
            id=row["id"],
            fingerprint=row["fingerprint"],
            listing=ListingInput.model_validate_json(row["listing_json"]),
            analysis=OpportunityAnalysis.model_validate_json(row["analysis_json"]),
            first_seen_at=datetime.fromisoformat(row["first_seen_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
            import_run_id=row["import_run_id"],
        )

    def list(self) -> list[StoredListing]:
        with connect(self.path) as connection:
            rows = connection.execute(
                "SELECT * FROM listings ORDER BY score DESC, confidence DESC, updated_at DESC"
            ).fetchall()
        return [self._from_row(row) for row in rows]

    def get(self, listing_id: int) -> StoredListing | None:
        with connect(self.path) as connection:
            row = connection.execute(
                "SELECT * FROM listings WHERE id = ?", (listing_id,)
            ).fetchone()
        return self._from_row(row) if row is not None else None

    def price_history(self, listing_id: int) -> builtins.list[dict[str, object]]:
        with connect(self.path) as connection:
            rows = connection.execute(
                """
                SELECT captured_at, listing_json, analysis_json
                FROM listing_snapshots
                WHERE listing_id = ?
                ORDER BY captured_at
                """,
                (listing_id,),
            ).fetchall()
        history = []
        for row in rows:
            listing = json.loads(row["listing_json"])
            analysis = json.loads(row["analysis_json"])
            history.append(
                {
                    "captured_at": row["captured_at"],
                    "price": listing["price"],
                    "score": analysis["opportunity_score"],
                }
            )
        return history
