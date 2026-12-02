import math
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

from flask import current_app

from app.models import (
    format_bytes,
    format_wib,
    get_db,
    parse_utc_iso,
    utc_now,
    utc_now_iso,
)

JPEG_SOI = b"\xff\xd8\xff"
JPEG_EOI = b"\xff\xd9"


def validate_jpeg_payload(raw_bytes: bytes, content_type: Optional[str]) -> Optional[str]:
    """Memvalidasi header Content-Type, ukuran maksimal 2 MB, dan magic bytes JPEG.

    Mengembalikan pesan error jika tidak valid, atau None jika valid.
    """
    ct = (content_type or "").split(";")[0].strip().lower()
    if ct not in ("image/jpeg", "image/jpg"):
        return "Content-Type harus image/jpeg."

    if not raw_bytes:
        return "Body request kosong; file JPEG tidak ditemukan."

    max_bytes = current_app.config.get("MAX_UPLOAD_SIZE_BYTES", 2 * 1024 * 1024)
    if len(raw_bytes) > max_bytes:
        return f"Ukuran foto melebihi batas maksimal {format_bytes(max_bytes)}."

    if not raw_bytes.startswith(JPEG_SOI) or not raw_bytes.endswith(JPEG_EOI):
        return "Format data bukan file JPEG yang valid."

    return None


def serialize_photo(row) -> dict:
    """Mengubah row tabel photos menjadi dictionary siap JSON/template."""
    return {
        "id": row["id"],
        "filename": row["filename"],
        "file_size": row["file_size"],
        "file_size_formatted": format_bytes(row["file_size"]),
        "device_id": row["device_id"],
        "captured_at": row["captured_at"],
        "captured_at_wib": format_wib(row["captured_at"]),
        "captured_date_wib": format_wib(row["captured_at"], "%d %b %Y"),
        "captured_time_wib": format_wib(row["captured_at"], "%H:%M:%S WIB"),
        "image_url": f"/photos/{row['id']}/file",
        "download_url": f"/photos/{row['id']}/download",
    }


def save_visitor_photo(raw_bytes: bytes, device_id: str) -> dict:
    """Menyimpan foto JPEG ke folder uploads dan mencatat metadata ke SQLite."""
    upload_dir = Path(current_app.config["UPLOAD_FOLDER"])
    upload_dir.mkdir(parents=True, exist_ok=True)

    now_utc = utc_now()
    tz_name = current_app.config.get("TIMEZONE", "Asia/Jakarta")
    now_wib = now_utc.astimezone(ZoneInfo(tz_name))
    unique_suffix = secrets.token_hex(4)
    filename = f"visitor_{now_wib.strftime('%Y%m%d_%H%M%S')}_{unique_suffix}.jpg"
    file_path = upload_dir / filename
    file_path.write_bytes(raw_bytes)

    relative_path = f"storage/uploads/{filename}"
    captured_at_iso = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
    file_size = len(raw_bytes)

    db = get_db()
    cursor = db.execute(
        """
        INSERT INTO photos (filename, filepath, file_size, device_id, captured_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (filename, relative_path, file_size, device_id, captured_at_iso),
    )
    db.commit()

    row = db.execute(
        "SELECT id, filename, filepath, file_size, device_id, captured_at FROM photos WHERE id = ?",
        (cursor.lastrowid,),
    ).fetchone()
    return serialize_photo(row)


def get_photo_by_id(photo_id: int) -> Optional[dict]:
    """Mengambil detail foto beserta path absolutnya berdasarkan ID."""
    db = get_db()
    row = db.execute(
        "SELECT id, filename, filepath, file_size, device_id, captured_at FROM photos WHERE id = ?",
        (photo_id,),
    ).fetchone()
    if row is None:
        return None
    data = serialize_photo(row)
    data["absolute_path"] = str(Path(current_app.config["UPLOAD_FOLDER"]) / row["filename"])
    return data


def get_latest_photo() -> Optional[dict]:
    """Mengambil foto pengunjung terakhir."""
    db = get_db()
    row = db.execute(
        "SELECT id, filename, filepath, file_size, device_id, captured_at "
        "FROM photos ORDER BY captured_at DESC, id DESC LIMIT 1"
    ).fetchone()
    return serialize_photo(row) if row else None


def list_photos(
    date_filter: Optional[str] = None,
    sort_order: str = "newest",
    page: int = 1,
    per_page: int = 12,
) -> dict:
    """Mengambil daftar foto dengan filter tanggal (WIB), pengurutan, dan pagination."""
    db = get_db()
    where_clauses = []
    params = []

    if date_filter:
        tz_name = current_app.config.get("TIMEZONE", "Asia/Jakarta")
        wib_tz = ZoneInfo(tz_name)
        try:
            target_date = datetime.strptime(date_filter.strip(), "%Y-%m-%d")
        except ValueError:
            raise ValueError("Format tanggal filter harus YYYY-MM-DD.")
        start_wib = target_date.replace(tzinfo=wib_tz)
        end_wib = start_wib + timedelta(days=1)
        start_utc_iso = start_wib.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        end_utc_iso = end_wib.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        where_clauses.append("captured_at >= ? AND captured_at < ?")
        params.extend([start_utc_iso, end_utc_iso])

    where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
    order_sql = (
        "ORDER BY captured_at ASC, id ASC"
        if sort_order == "oldest"
        else "ORDER BY captured_at DESC, id DESC"
    )

    page = max(1, page)
    per_page = max(1, min(per_page, 60))
    offset = (page - 1) * per_page

    total_row = db.execute(
        f"SELECT COUNT(*) AS cnt FROM photos {where_sql}",
        params,
    ).fetchone()
    total_items = total_row["cnt"]
    total_pages = max(1, math.ceil(total_items / per_page)) if total_items > 0 else 1
    if page > total_pages:
        page = total_pages
        offset = (page - 1) * per_page

    rows = db.execute(
        f"SELECT id, filename, filepath, file_size, device_id, captured_at "
        f"FROM photos {where_sql} {order_sql} LIMIT ? OFFSET ?",
        [*params, per_page, offset],
    ).fetchall()

    return {
        "items": [serialize_photo(r) for r in rows],
        "pagination": {
            "page": page,
            "per_page": per_page,
            "total_items": total_items,
            "total_pages": total_pages,
            "has_prev": page > 1,
            "has_next": page < total_pages,
        },
        "filters": {
            "date": date_filter or "",
            "sort": "oldest" if sort_order == "oldest" else "newest",
        },
    }


def delete_photo_by_id(photo_id: int) -> Optional[dict]:
    """Menghapus file JPEG dari disk dan metadata foto dari SQLite."""
    db = get_db()
    row = db.execute(
        "SELECT id, filename, filepath, file_size FROM photos WHERE id = ?",
        (photo_id,),
    ).fetchone()
    if row is None:
        return None

    file_path = Path(current_app.config["UPLOAD_FOLDER"]) / row["filename"]
    if file_path.exists():
        file_path.unlink()

    db.execute("DELETE FROM photos WHERE id = ?", (photo_id,))
    db.commit()
    return {
        "id": row["id"],
        "filename": row["filename"],
        "file_size": row["file_size"],
    }


def get_dashboard_statistics() -> dict:
    """Menghitung statistik dashboard: total foto, pengunjung hari ini, bel terakhir, dan grafik 7 hari."""
    db = get_db()
    tz_name = current_app.config.get("TIMEZONE", "Asia/Jakarta")
    wib_tz = ZoneInfo(tz_name)
    now_wib = utc_now().astimezone(wib_tz)

    today_start_wib = now_wib.replace(hour=0, minute=0, second=0, microsecond=0)
    today_start_utc_iso = today_start_wib.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    seven_days_start_wib = today_start_wib - timedelta(days=6)
    seven_days_start_utc_iso = seven_days_start_wib.astimezone(timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )

    total_photos = db.execute("SELECT COUNT(*) AS cnt FROM photos").fetchone()["cnt"]
    today_visitors = db.execute(
        "SELECT COUNT(*) AS cnt FROM photos WHERE captured_at >= ?",
        (today_start_utc_iso,),
    ).fetchone()["cnt"]

    latest = get_latest_photo()

    # Siapkan bucket 7 hari terakhir (WIB)
    day_buckets = {}
    day_labels = []
    for offset in range(6, -1, -1):
        day_dt = today_start_wib - timedelta(days=offset)
        key = day_dt.strftime("%Y-%m-%d")
        day_buckets[key] = 0
        day_labels.append({"key": key, "label": day_dt.strftime("%d %b")})

    recent_rows = db.execute(
        "SELECT captured_at FROM photos WHERE captured_at >= ?",
        (seven_days_start_utc_iso,),
    ).fetchall()

    for row in recent_rows:
        dt_utc = parse_utc_iso(row["captured_at"])
        if dt_utc is not None:
            day_key = dt_utc.astimezone(wib_tz).strftime("%Y-%m-%d")
            if day_key in day_buckets:
                day_buckets[day_key] += 1

    chart_labels = [d["label"] for d in day_labels]
    chart_values = [day_buckets[d["key"]] for d in day_labels]

    recent_history_rows = db.execute(
        "SELECT id, filename, filepath, file_size, device_id, captured_at "
        "FROM photos ORDER BY captured_at DESC, id DESC LIMIT 6"
    ).fetchall()

    return {
        "total_photos": total_photos,
        "today_visitors": today_visitors,
        "last_bell_time_wib": latest["captured_at_wib"] if latest else "Belum ada aktivitas",
        "last_bell_at": latest["captured_at"] if latest else None,
        "latest_photo": latest,
        "recent_photos": [serialize_photo(r) for r in recent_history_rows],
        "chart": {
            "labels": chart_labels,
            "values": chart_values,
        },
        "server_time_wib": format_wib(utc_now_iso()),
    }
