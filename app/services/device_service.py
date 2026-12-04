from typing import Optional
from urllib.parse import urlparse

from flask import current_app

from app.models import format_wib, get_db, parse_utc_iso, utc_now, utc_now_iso


def get_primary_device() -> Optional[dict]:
    """Mengambil data perangkat utama beserta status online/offline."""
    db = get_db()
    row = db.execute(
        "SELECT id, device_id, name, stream_url, last_heartbeat, created_at, updated_at "
        "FROM devices ORDER BY id ASC LIMIT 1"
    ).fetchone()
    if row is None:
        return None
    return serialize_device(row)


def serialize_device(row) -> dict:
    """Mengubah row database perangkat menjadi dictionary lengkap dengan status."""
    timeout_seconds = current_app.config.get("HEARTBEAT_TIMEOUT_SECONDS", 90)
    last_hb_iso = row["last_heartbeat"]
    last_hb_dt = parse_utc_iso(last_hb_iso)

    is_online = False
    seconds_since_heartbeat = None
    if last_hb_dt is not None:
        delta = (utc_now() - last_hb_dt).total_seconds()
        seconds_since_heartbeat = max(0, int(delta))
        is_online = delta <= timeout_seconds

    return {
        "id": row["id"],
        "device_id": row["device_id"],
        "name": row["name"],
        "stream_url": current_app.config.get("LIVE_SERVER_URL", row["stream_url"]).rstrip("/"),
        "live_server_url": current_app.config.get("LIVE_SERVER_URL", row["stream_url"]).rstrip("/"),
        "last_heartbeat": last_hb_iso,
        "last_heartbeat_wib": format_wib(last_hb_iso) if last_hb_iso else "Belum ada heartbeat",
        "seconds_since_heartbeat": seconds_since_heartbeat,
        "status": "online" if is_online else "offline",
        "is_online": is_online,
        "heartbeat_timeout_seconds": timeout_seconds,
        "updated_at": row["updated_at"],
        "updated_at_wib": format_wib(row["updated_at"]),
    }


def record_heartbeat(device_id: str) -> dict:
    """Memperbarui timestamp heartbeat terakhir untuk perangkat."""
    db = get_db()
    now = utc_now_iso()
    db.execute(
        "UPDATE devices SET last_heartbeat = ?, updated_at = ? WHERE device_id = ?",
        (now, now, device_id),
    )
    db.commit()
    row = db.execute(
        "SELECT id, device_id, name, stream_url, last_heartbeat, created_at, updated_at "
        "FROM devices WHERE device_id = ?",
        (device_id,),
    ).fetchone()
    return serialize_device(row)


def validate_stream_url(url: str) -> str:
    """Memvalidasi URL live streaming MJPEG (http/https)."""
    clean_url = url.strip()
    if not clean_url:
        raise ValueError("URL live streaming tidak boleh kosong.")
    parsed = urlparse(clean_url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("URL live streaming harus berupa URL http:// atau https:// yang valid.")
    return clean_url


def update_device_settings(name: str, device_id: str, stream_url: Optional[str] = None) -> dict:
    """Memperbarui nama perangkat dan device_id (serta stream_url opsional)."""
    clean_name = name.strip()
    clean_device_id = device_id.strip()

    if not clean_name:
        raise ValueError("Nama perangkat tidak boleh kosong.")
    if not clean_device_id:
        raise ValueError("Device ID tidak boleh kosong.")
    if len(clean_device_id) > 64:
        raise ValueError("Device ID maksimal 64 karakter.")

    db = get_db()
    current = get_primary_device()
    if current is None:
        raise ValueError("Data perangkat tidak ditemukan.")

    clean_stream_url = (
        validate_stream_url(stream_url)
        if stream_url and stream_url.strip()
        else current["live_server_url"]
    )

    now = utc_now_iso()
    db.execute(
        "UPDATE devices SET name = ?, device_id = ?, stream_url = ?, updated_at = ? WHERE id = ?",
        (clean_name, clean_device_id, clean_stream_url, now, current["id"]),
    )
    db.commit()
    return get_primary_device()
