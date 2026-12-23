"""SQLite access layer.

Every query in the app uses parameter placeholders (``?``), never string
formatting, so user input can't change the meaning of a statement.
"""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path

from config import settings


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(settings.database_path, timeout=10)
    conn.row_factory = sqlite3.Row
    # SQLite ignores foreign keys unless this is switched on for each connection.
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 10000")
    return conn


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, ddl: str) -> None:
    """Add a column to an existing table if it isn't there yet (light migration)."""
    existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
    if column not in existing:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")


def create_tables() -> None:
    db_path = Path(settings.database_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    conn = get_connection()
    try:
        conn.execute("PRAGMA journal_mode = WAL")

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                phone TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                token_version INTEGER NOT NULL DEFAULT 0,
                failed_login_attempts INTEGER NOT NULL DEFAULT 0,
                locked_until TEXT,
                created_at TEXT NOT NULL,
                last_login_at TEXT
            )
            """
        )
        # Columns added after the first version of the schema.
        _ensure_column(conn, "users", "token_version", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "users", "failed_login_attempts", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "users", "locked_until", "TEXT")
        _ensure_column(conn, "users", "last_login_at", "TEXT")

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS journeys (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                source TEXT NOT NULL,
                destination TEXT NOT NULL,
                route_id TEXT,
                route_name TEXT,
                mode TEXT,
                distance_km REAL,
                duration_min REAL,
                additional_minutes REAL,
                estimated_safety_score INTEGER,
                risk_level TEXT,
                status TEXT NOT NULL,
                started_at TEXT NOT NULL,
                completed_at TEXT
            )
            """
        )
        for column, ddl in (
            ("route_json", "TEXT"),
            ("off_route_count", "INTEGER NOT NULL DEFAULT 0"),
            ("last_deviation_alert_at", "TEXT"),
            ("silent_alert_at", "TEXT"),
            ("sos_at", "TEXT"),
            ("last_lat", "REAL"),
            ("last_lon", "REAL"),
            ("last_accuracy_m", "REAL"),
            ("last_location_at", "TEXT"),
            ("route_id", "TEXT"),
            ("distance_km", "REAL"),
            ("duration_min", "REAL"),
            ("additional_minutes", "REAL"),
            ("estimated_safety_score", "INTEGER"),
            ("risk_level", "TEXT"),
        ):
            _ensure_column(conn, "journeys", column, ddl)
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_journeys_user_started "
            "ON journeys(user_id, started_at DESC)"
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS user_profile (
                id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                profile_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )

        # The primary key is (user_id, id) so one user's contact ids can never
        # collide with, or overwrite, another user's.
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS trusted_contacts (
                id TEXT NOT NULL,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                name TEXT NOT NULL,
                relationship TEXT NOT NULL,
                phone TEXT NOT NULL,
                email TEXT,
                notify_on_start INTEGER NOT NULL DEFAULT 1,
                notify_on_deviation INTEGER NOT NULL DEFAULT 1,
                emergency_priority TEXT NOT NULL DEFAULT 'Secondary',
                PRIMARY KEY (user_id, id)
            )
            """
        )

        _ensure_column(conn, "trusted_contacts", "phone_e164", "TEXT")
        _ensure_column(conn, "trusted_contacts", "verified", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "trusted_contacts", "verified_at", "TEXT")

        # One-time codes proving a contact agreed to be added. Not tied to the
        # contacts table because that table is rewritten on every profile save.
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS contact_verifications (
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                contact_id TEXT NOT NULL,
                phone_e164 TEXT NOT NULL,
                code_hash TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                PRIMARY KEY (user_id, contact_id)
            )
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS journey_locations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                journey_id TEXT NOT NULL REFERENCES journeys(id) ON DELETE CASCADE,
                lat REAL NOT NULL,
                lon REAL NOT NULL,
                accuracy_m REAL,
                speed_mps REAL,
                recorded_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_locations_journey ON journey_locations(journey_id, id)"
        )

        # Only a hash of the tracking token is stored. The nonce lets the owner's
        # own journey view rebuild the link without keeping the token itself.
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS journey_shares (
                token_hash TEXT PRIMARY KEY,
                journey_id TEXT NOT NULL UNIQUE REFERENCES journeys(id) ON DELETE CASCADE,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                nonce TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                revoked_at TEXT,
                created_at TEXT NOT NULL
            )
            """
        )

        # Audit trail and spending cap for SMS. Message text is NOT stored.
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sms_log (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                journey_id TEXT,
                contact_id TEXT,
                kind TEXT NOT NULL,
                status TEXT NOT NULL,
                provider_id TEXT,
                error TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sms_user_time ON sms_log(user_id, created_at)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sms_journey ON sms_log(journey_id, contact_id, kind)")

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS journey_reports (
                id TEXT PRIMARY KEY,
                journey_id TEXT NOT NULL REFERENCES journeys(id) ON DELETE CASCADE,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                category TEXT NOT NULL,
                note TEXT NOT NULL DEFAULT '',
                latitude REAL,
                longitude REAL,
                created_at TEXT NOT NULL
            )
            """
        )

        conn.commit()
    finally:
        conn.close()

    # The database holds personal data: keep it readable by the owner only.
    try:
        os.chmod(db_path, 0o600)
    except OSError:
        pass  # e.g. Windows, or a read-only mount
