import base64
import hashlib
import hmac
import json
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app import create_app
from app.services.storage_service import cleanup_expired_photos
from config import TestConfig

# Payload JPEG minimal yang valid (SOI + APP0 + EOI)
SAMPLE_JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9"


@pytest.fixture()
def app(tmp_path):
    """Menyiapkan instance aplikasi Flask terisolasi untuk setiap pengujian."""

    class LocalTestConfig(TestConfig):
        DATABASE_PATH = str(tmp_path / "test_smartbell.db")
        UPLOAD_FOLDER = str(tmp_path / "uploads")
        MAX_UPLOAD_SIZE_BYTES = 2 * 1024 * 1024

    flask_app = create_app(LocalTestConfig)
    yield flask_app


@pytest.fixture()
def client(app):
    return app.test_client()


def login_as_admin(client):
    """Helper untuk login admin dan mengambil CSRF token dari session."""
    # GET /login untuk menginisialisasi csrf_token di session
    client.get("/login")
    with client.session_transaction() as sess:
        csrf_token = sess["csrf_token"]

    resp = client.post(
        "/login",
        data={
            "username": TestConfig.ADMIN_USERNAME,
            "password": TestConfig.ADMIN_PASSWORD,
            "csrf_token": csrf_token,
        },
        follow_redirects=False,
    )
    assert resp.status_code == 302
    with client.session_transaction() as sess:
        return sess["csrf_token"]


def test_authentication_and_protected_routes(client):
    """Memastikan halaman & API admin tidak dapat diakses tanpa login."""
    assert client.get("/").status_code == 302
    assert client.get("/live").status_code == 302
    assert client.get("/history").status_code == 302
    assert client.get("/storage").status_code == 302
    assert client.get("/settings").status_code == 302
    assert client.get("/api/statistics").status_code == 401
    assert client.get("/api/photos").status_code == 401

    # Login gagal dengan password salah
    client.get("/login")
    with client.session_transaction() as sess:
        csrf = sess["csrf_token"]
    bad_login = client.post(
        "/login",
        data={"username": "testadmin", "password": "wrong", "csrf_token": csrf},
    )
    assert bad_login.status_code == 200
    assert "tidak valid" in bad_login.get_data(as_text=True).lower()

    # Login berhasil
    login_as_admin(client)
    assert client.get("/").status_code == 200
    assert client.get("/live").status_code == 200
    assert client.get("/history").status_code == 200
    assert client.get("/storage").status_code == 200
    assert client.get("/settings").status_code == 200
    assert client.get("/api/statistics").status_code == 200


def test_upload_validation_and_success(app, client):
    """Menguji validasi API key, Device ID, format JPEG, ukuran maks 2MB, dan upload sukses."""
    # Tanpa API key -> 401
    res_no_key = client.post(
        "/api/upload",
        data=SAMPLE_JPEG,
        content_type="image/jpeg",
        headers={"X-Device-ID": TestConfig.DEVICE_ID},
    )
    assert res_no_key.status_code == 401

    # Device ID tidak terdaftar -> 403
    res_bad_dev = client.post(
        "/api/upload",
        data=SAMPLE_JPEG,
        content_type="image/jpeg",
        headers={"X-API-Key": TestConfig.DEVICE_API_KEY, "X-Device-ID": "unknown-cam"},
    )
    assert res_bad_dev.status_code == 403

    # Bukan JPEG -> 400
    res_bad_jpeg = client.post(
        "/api/upload",
        data=b"not-a-jpeg-file",
        content_type="image/jpeg",
        headers={
            "X-API-Key": TestConfig.DEVICE_API_KEY,
            "X-Device-ID": TestConfig.DEVICE_ID,
        },
    )
    assert res_bad_jpeg.status_code == 400

    # Melebihi 2 MB -> 400
    oversized = b"\xff\xd8\xff" + (b"\x00" * (2 * 1024 * 1024 + 10)) + b"\xff\xd9"
    res_too_big = client.post(
        "/api/upload",
        data=oversized,
        content_type="image/jpeg",
        headers={
            "X-API-Key": TestConfig.DEVICE_API_KEY,
            "X-Device-ID": TestConfig.DEVICE_ID,
        },
    )
    assert res_too_big.status_code == 400

    # Upload valid -> 201 Created
    res_ok = client.post(
        "/api/upload",
        data=SAMPLE_JPEG,
        content_type="image/jpeg",
        headers={
            "X-API-Key": TestConfig.DEVICE_API_KEY,
            "X-Device-ID": TestConfig.DEVICE_ID,
        },
    )
    assert res_ok.status_code == 201
    body = res_ok.get_json()
    photo = body["photo"]
    saved_file = Path(app.config["UPLOAD_FOLDER"]) / photo["filename"]
    assert saved_file.exists()
    assert saved_file.read_bytes() == SAMPLE_JPEG

    # Foto tidak boleh diakses tanpa login
    assert client.get(f"/photos/{photo['id']}/file").status_code == 302

    # Setelah login, foto dapat diakses
    login_as_admin(client)
    file_resp = client.get(f"/photos/{photo['id']}/file")
    assert file_resp.status_code == 200
    assert file_resp.data == SAMPLE_JPEG


def test_heartbeat_and_device_status(client):
    """Menguji heartbeat perangkat memperbarui status menjadi online."""
    login_as_admin(client)
    before = client.get("/api/device/status").get_json()["device"]
    assert before["is_online"] is False

    hb = client.post(
        "/api/heartbeat",
        headers={
            "X-API-Key": TestConfig.DEVICE_API_KEY,
            "X-Device-ID": TestConfig.DEVICE_ID,
        },
    )
    assert hb.status_code == 200
    assert hb.get_json()["device"]["is_online"] is True


def test_storage_and_delete_photo(app, client):
    """Menguji informasi penyimpanan, proteksi CSRF saat hapus, dan penghapusan file + DB."""
    upload = client.post(
        "/api/upload",
        data=SAMPLE_JPEG,
        content_type="image/jpeg",
        headers={
            "X-API-Key": TestConfig.DEVICE_API_KEY,
            "X-Device-ID": TestConfig.DEVICE_ID,
        },
    )
    photo = upload.get_json()["photo"]
    photo_id = photo["id"]
    file_path = Path(app.config["UPLOAD_FOLDER"]) / photo["filename"]
    assert file_path.exists()

    csrf_token = login_as_admin(client)

    storage_data = client.get("/api/storage").get_json()
    assert storage_data["total_photos"] == 1
    assert storage_data["used_bytes"] == len(SAMPLE_JPEG)

    # Hapus tanpa CSRF token -> 403
    res_no_csrf = client.delete(f"/api/photos/{photo_id}")
    assert res_no_csrf.status_code == 403

    # Hapus dengan CSRF token -> 200 & file terhapus
    res_del = client.delete(
        f"/api/photos/{photo_id}",
        headers={"X-CSRF-Token": csrf_token},
    )
    assert res_del.status_code == 200
    assert not file_path.exists()

    storage_after = client.get("/api/storage").get_json()
    assert storage_after["total_photos"] == 0


def test_auto_delete_expired_photos(app, client):
    """Menguji fitur auto-delete menghapus foto berumur > retention_days beserta metadata."""
    # Upload 2 foto
    res1 = client.post(
        "/api/upload",
        data=SAMPLE_JPEG,
        content_type="image/jpeg",
        headers={
            "X-API-Key": TestConfig.DEVICE_API_KEY,
            "X-Device-ID": TestConfig.DEVICE_ID,
        },
    )
    res2 = client.post(
        "/api/upload",
        data=SAMPLE_JPEG,
        content_type="image/jpeg",
        headers={
            "X-API-Key": TestConfig.DEVICE_API_KEY,
            "X-Device-ID": TestConfig.DEVICE_ID,
        },
    )
    old_photo = res1.get_json()["photo"]
    fresh_photo = res2.get_json()["photo"]

    # Mundurkan timestamp foto pertama menjadi 10 hari yang lalu
    ten_days_ago = (datetime.now(timezone.utc) - timedelta(days=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    conn = sqlite3.connect(app.config["DATABASE_PATH"])
    conn.execute("UPDATE photos SET captured_at = ? WHERE id = ?", (ten_days_ago, old_photo["id"]))
    conn.commit()
    conn.close()

    # Jalankan cleanup (default retention = 7 hari)
    result = cleanup_expired_photos(
        db_path=app.config["DATABASE_PATH"],
        upload_folder=app.config["UPLOAD_FOLDER"],
        trigger_source="scheduled",
    )
    assert result["skipped"] is False
    assert result["deleted_count"] == 1

    old_file = Path(app.config["UPLOAD_FOLDER"]) / old_photo["filename"]
    fresh_file = Path(app.config["UPLOAD_FOLDER"]) / fresh_photo["filename"]
    assert not old_file.exists()
    assert fresh_file.exists()

    login_as_admin(client)
    photos_list = client.get("/api/photos").get_json()
    assert photos_list["pagination"]["total_items"] == 1
    assert photos_list["items"][0]["id"] == fresh_photo["id"]


def test_live_stream_token_generation_and_auth(client):
    """Menguji endpoint /api/live/token hanya untuk admin dan format token HMAC-SHA256 sesuai spesifikasi."""
    # Tidak boleh diakses tanpa login
    unauth = client.get("/api/live/token")
    assert unauth.status_code == 401

    login_as_admin(client)
    resp = client.get("/api/live/token")
    assert resp.status_code == 200

    data = resp.get_json()
    assert data["live_server_url"] == TestConfig.LIVE_SERVER_URL
    assert data["device_id"] == TestConfig.DEVICE_ID
    assert "LIVE_SERVER_SECRET" not in json.dumps(data)
    assert TestConfig.LIVE_SERVER_SECRET not in json.dumps(data)
    assert TestConfig.DEVICE_API_KEY not in json.dumps(data)

    token = data["token"]
    assert "." in token
    payload_b64, sig_b64 = token.split(".", 1)
    assert "=" not in payload_b64
    assert "=" not in sig_b64

    # Verifikasi signature HMAC-SHA256 terhadap payload_b64
    expected_sig = base64.urlsafe_b64encode(
        hmac.new(
            TestConfig.LIVE_SERVER_SECRET.encode("utf-8"),
            payload_b64.encode("ascii"),
            hashlib.sha256,
        ).digest()
    ).rstrip(b"=").decode("ascii")
    assert hmac.compare_digest(sig_b64, expected_sig)

    # Verifikasi isi payload JSON
    padded_payload = payload_b64 + "=" * (-len(payload_b64) % 4)
    payload = json.loads(base64.urlsafe_b64decode(padded_payload).decode("utf-8"))
    assert payload["device_id"] == TestConfig.DEVICE_ID
    assert payload["scope"] == "stream"
    assert isinstance(payload["exp"], int)
    assert payload["exp"] > int(time.time())
