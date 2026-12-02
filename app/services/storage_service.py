import shutil
import sqlite3
from datetime import timedelta
from pathlib import Path
from typing import Optional

from flask import current_app

from app.models import format_bytes, format_wib, get_db, utc_now, utc_now_iso


def get_auto_delete_settings() -> dict:
    """Mengambil pengaturan auto-delete dari database."""
    db = get_db()
    row = db.execute(
        "SELECT enabled, retention_days, last_cleanup_at, updated_at "
        "FROM auto_delete_settings WHERE id = 1"
    ).fetchone()
    if row is None:
        return {
            "enabled": True,
            "retention_days": current_app.config.get("DEFAULT_RETENTION_DAYS", 7),
            "last_cleanup_at": None,
            "last_cleanup_wib": "Belum pernah dijalankan",
            "updated_at": utc_now_iso(),
            "updated_at_wib": format_wib(utc_now_iso()),
        }
    return {
        "enabled": bool(row["enabled"]),
        "retention_days": row["retention_days"],
        "last_cleanup_at": row["last_cleanup_at"],
        "last_cleanup_wib": (
            format_wib(row["last_cleanup_at"])
            if row["last_cleanup_at"]
            else "Belum pernah dijalankan"
        ),
        "updated_at": row["updated_at"],
        "updated_at_wib": format_wib(row["updated_at"]),
    }


def update_auto_delete_settings(enabled: bool, retention_days: int) -> dict:
    """Memperbarui pengaturan auto-delete (aktif/nonaktif dan durasi penyimpanan)."""
    allowed = current_app.config.get("ALLOWED_RETENTION_DAYS", (3, 7, 14, 30))
    if retention_days not in allowed:
        raise ValueError(f"Durasi penyimpanan harus salah satu dari: {', '.join(map(str, allowed))} hari.")

    db = get_db()
    now = utc_now_iso()
    db.execute(
        "UPDATE auto_delete_settings SET enabled = ?, retention_days = ?, updated_at = ? WHERE id = 1",
        (1 if enabled else 0, retention_days, now),
    )
    db.commit()
    return get_auto_delete_settings()


def get_storage_overview() -> dict:
    """Mengambil informasi lengkap penyimpanan foto, kapasitas disk, dan log pembersihan."""
    db = get_db()
    stats = db.execute(
        "SELECT COUNT(*) AS total_photos, COALESCE(SUM(file_size), 0) AS total_bytes FROM photos"
    ).fetchone()

    upload_dir = Path(current_app.config["UPLOAD_FOLDER"])
    upload_dir.mkdir(parents=True, exist_ok=True)
    disk = shutil.disk_usage(upload_dir)

    logs_rows = db.execute(
        "SELECT id, deleted_count, freed_bytes, retention_days, trigger_source, executed_at, details "
        "FROM cleanup_logs ORDER BY executed_at DESC, id DESC LIMIT 10"
    ).fetchall()

    cleanup_logs = [
        {
            "id": r["id"],
            "deleted_count": r["deleted_count"],
            "freed_bytes": r["freed_bytes"],
            "freed_formatted": format_bytes(r["freed_bytes"]),
            "retention_days": r["retention_days"],
            "trigger_source": r["trigger_source"],
            "executed_at": r["executed_at"],
            "executed_at_wib": format_wib(r["executed_at"]),
            "details": r["details"] or "",
        }
        for r in logs_rows
    ]

    total_bytes = int(stats["total_bytes"])
    return {
        "total_photos": int(stats["total_photos"]),
        "used_bytes": total_bytes,
        "used_formatted": format_bytes(total_bytes),
        "disk_total_bytes": disk.total,
        "disk_total_formatted": format_bytes(disk.total),
        "disk_free_bytes": disk.free,
        "disk_free_formatted": format_bytes(disk.free),
        "disk_used_percent": round(((disk.total - disk.free) / disk.total) * 100, 1)
        if disk.total > 0
        else 0.0,
        "auto_delete": get_auto_delete_settings(),
        "cleanup_logs": cleanup_logs,
    }


def cleanup_expired_photos(
    db_path: Optional[str] = None,
    upload_folder: Optional[str] = None,
    trigger_source: str = "scheduled",
    force: bool = False,
) -> dict:
    """Menghapus foto dan metadata yang berumur lebih dari retention_days.

    Dapat dipanggil dari Flask request context maupun standalone scheduler.py.
    """
    resolved_db = db_path or current_app.config["DATABASE_PATH"]
    resolved_upload = Path(upload_folder or current_app.config["UPLOAD_FOLDER"])

    conn = sqlite3.connect(resolved_db)
    conn.row_factory = sqlite3.Row
    try:
        settings = conn.execute(
            "SELECT enabled, retention_days FROM auto_delete_settings WHERE id = 1"
        ).fetchone()

        if settings is None:
            return {"skipped": True, "reason": "Pengaturan auto-delete belum tersedia."}

        enabled = bool(settings["enabled"])
        retention_days = int(settings["retention_days"])
        now_dt = utc_now()
        now_iso = now_dt.strftime("%Y-%m-%dT%H:%M:%SZ")

        if not enabled and not force:
            return {
                "skipped": True,
                "reason": "Auto-delete sedang dinonaktifkan.",
                "deleted_count": 0,
                "freed_bytes": 0,
                "retention_days": retention_days,
            }

        cutoff_dt = now_dt - timedelta(days=retention_days)
        cutoff_iso = cutoff_dt.strftime("%Y-%m-%dT%H:%M:%SZ")

        expired_rows = conn.execute(
            "SELECT id, filename, file_size FROM photos WHERE captured_at < ?",
            (cutoff_iso,),
        ).fetchall()

        deleted_count = 0
        freed_bytes = 0
        for row in expired_rows:
            file_path = resolved_upload / row["filename"]
            if file_path.exists():
                file_path.unlink()
            conn.execute("DELETE FROM photos WHERE id = ?", (row["id"],))
            deleted_count += 1
            freed_bytes += int(row["file_size"])

        details = (
            f"Menghapus {deleted_count} foto berumur > {retention_days} hari."
            if deleted_count > 0
            else f"Tidak ada foto yang melewati batas {retention_days} hari."
        )

        conn.execute(
            "UPDATE auto_delete_settings SET last_cleanup_at = ?, updated_at = ? WHERE id = 1",
            (now_iso, now_iso),
        )
        conn.execute(
            """
            INSERT INTO cleanup_logs (deleted_count, freed_bytes, retention_days, trigger_source, executed_at, details)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (deleted_count, freed_bytes, retention_days, trigger_source, now_iso, details),
        )
        conn.commit()

        return {
            "skipped": False,
            "deleted_count": deleted_count,
            "freed_bytes": freed_bytes,
            "freed_formatted": format_bytes(freed_bytes),
            "retention_days": retention_days,
            "trigger_source": trigger_source,
            "executed_at": now_iso,
            "details": details,
        }
    finally:
        conn.close()
