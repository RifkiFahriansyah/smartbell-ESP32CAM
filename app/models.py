import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

from flask import current_app, g


def utc_now() -> datetime:
    """Mengembalikan waktu UTC saat ini dengan tzinfo=timezone.utc."""
    return datetime.now(timezone.utc)


def utc_now_iso() -> str:
    """Mengembalikan string ISO-8601 UTC saat ini (akhiran Z)."""
    return utc_now().strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_utc_iso(iso_str: Optional[str]) -> Optional[datetime]:
    """Mengonversi string ISO-8601 UTC menjadi objek datetime aware UTC."""
    if not iso_str:
        return None
    normalized = iso_str.replace("Z", "+00:00")
    dt = datetime.fromisoformat(normalized)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def format_wib(iso_str: Optional[str], fmt: str = "%d %b %Y, %H:%M:%S WIB") -> str:
    """Mengonversi timestamp UTC ISO ke string waktu Asia/Jakarta (WIB)."""
    dt = parse_utc_iso(iso_str)
    if dt is None:
        return "-"
    tz_name = current_app.config.get("TIMEZONE", "Asia/Jakarta") if current_app else "Asia/Jakarta"
    wib_dt = dt.astimezone(ZoneInfo(tz_name))
    return wib_dt.strftime(fmt)


def format_bytes(num_bytes: Optional[int]) -> str:
    """Memformat ukuran byte menjadi string yang mudah dibaca (B, KB, MB, GB)."""
    if num_bytes is None:
        return "0 B"
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024.0 or unit == "TB":
            if unit == "B":
                return f"{int(size)} B"
            return f"{size:.2f} {unit}"
        size /= 1024.0
    return f"{size:.2f} TB"


def get_db() -> sqlite3.Connection:
    """Mengambil koneksi SQLite per-request dari Flask g."""
    if "db" not in g:
        db_path = current_app.config["DATABASE_PATH"]
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(db_path, detect_types=sqlite3.PARSE_DECLTYPES)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        g.db = conn
    return g.db


def close_db(e=None) -> None:
    """Menutup koneksi SQLite di akhir request."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(app) -> None:
    """Membuat tabel SQLite dan data default jika belum ada."""
    db_path = Path(app.config["DATABASE_PATH"])
    db_path.parent.mkdir(parents=True, exist_ok=True)
    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        conn.executescript(
            """
            PRAGMA foreign_keys = ON;

            CREATE TABLE IF NOT EXISTS admins (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS devices (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                device_id TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                stream_url TEXT NOT NULL,
                last_heartbeat TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS photos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT NOT NULL UNIQUE,
                filepath TEXT NOT NULL,
                file_size INTEGER NOT NULL,
                device_id TEXT NOT NULL,
                captured_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_photos_captured_at
                ON photos (captured_at DESC);

            CREATE TABLE IF NOT EXISTS auto_delete_settings (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                enabled INTEGER NOT NULL DEFAULT 1,
                retention_days INTEGER NOT NULL DEFAULT 7,
                last_cleanup_at TEXT,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS cleanup_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                deleted_count INTEGER NOT NULL DEFAULT 0,
                freed_bytes INTEGER NOT NULL DEFAULT 0,
                retention_days INTEGER NOT NULL,
                trigger_source TEXT NOT NULL,
                executed_at TEXT NOT NULL,
                details TEXT
            );
            """
        )

        now = utc_now_iso()

        # Inisialisasi perangkat default jika belum ada
        existing_device = conn.execute(
            "SELECT id FROM devices WHERE device_id = ?",
            (app.config["DEVICE_ID"],),
        ).fetchone()
        if existing_device is None:
            conn.execute(
                """
                INSERT INTO devices (device_id, name, stream_url, last_heartbeat, created_at, updated_at)
                VALUES (?, ?, ?, NULL, ?, ?)
                """,
                (
                    app.config["DEVICE_ID"],
                    app.config["DEVICE_NAME"],
                    app.config["DEFAULT_STREAM_URL"],
                    now,
                    now,
                ),
            )

        # Inisialisasi pengaturan auto-delete default jika belum ada
        existing_auto_delete = conn.execute(
            "SELECT id FROM auto_delete_settings WHERE id = 1"
        ).fetchone()
        if existing_auto_delete is None:
            conn.execute(
                """
                INSERT INTO auto_delete_settings (id, enabled, retention_days, last_cleanup_at, updated_at)
                VALUES (1, 1, ?, NULL, ?)
                """,
                (app.config["DEFAULT_RETENTION_DAYS"], now),
            )

        conn.commit()
    finally:
        conn.close()
