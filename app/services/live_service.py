import base64
import hashlib
import hmac
import json
import time
from typing import Optional

from flask import current_app

from app.services.device_service import get_primary_device


def _b64url_encode(data: bytes) -> str:
    """Melakukan encoding base64url tanpa padding '='."""
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def generate_stream_token(
    device_id: str,
    secret: Optional[str] = None,
    ttl_seconds: Optional[int] = None,
    now_ts: Optional[int] = None,
) -> dict:
    """Membuat token akses streaming sementara bertanda tangan HMAC-SHA256.

    Format token:
        base64url(JSON({"device_id": ..., "scope": "stream", "exp": ...}))
        + "." +
        base64url(HMAC_SHA256(secret, payload_b64))
    """
    resolved_secret = secret if secret is not None else current_app.config["LIVE_SERVER_SECRET"]
    resolved_ttl = ttl_seconds if ttl_seconds is not None else current_app.config.get("LIVE_TOKEN_TTL_SECONDS", 120)
    current_unix = int(now_ts if now_ts is not None else time.time())
    expires_at = current_unix + int(resolved_ttl)

    payload = {
        "device_id": device_id,
        "scope": "stream",
        "exp": expires_at,
    }
    payload_bytes = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    payload_b64 = _b64url_encode(payload_bytes)

    signature_bytes = hmac.new(
        resolved_secret.encode("utf-8"),
        payload_b64.encode("ascii"),
        hashlib.sha256,
    ).digest()
    signature_b64 = _b64url_encode(signature_bytes)

    return {
        "token": f"{payload_b64}.{signature_b64}",
        "device_id": device_id,
        "scope": "stream",
        "expires_at": expires_at,
        "ttl_seconds": int(resolved_ttl),
    }


def get_live_stream_config() -> dict:
    """Mengembalikan konfigurasi non-rahasia streaming relay server + token baru."""
    device = get_primary_device()
    device_id = device["device_id"] if device else current_app.config["DEVICE_ID"]
    live_server_url = current_app.config["LIVE_SERVER_URL"].rstrip("/")
    token_data = generate_stream_token(device_id=device_id)

    return {
        "live_server_url": live_server_url,
        "device_id": device_id,
        "token": token_data["token"],
        "expires_at": token_data["expires_at"],
        "ttl_seconds": token_data["ttl_seconds"],
    }
