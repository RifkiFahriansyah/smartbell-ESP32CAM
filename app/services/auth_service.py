import hmac
import secrets
from functools import wraps
from typing import Optional

from flask import current_app, jsonify, redirect, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from app.models import get_db, utc_now_iso


def get_admin_by_username(username: str):
    """Mengambil data admin berdasarkan username."""
    db = get_db()
    return db.execute(
        "SELECT id, username, password_hash, created_at FROM admins WHERE username = ?",
        (username.strip(),),
    ).fetchone()


def admin_exists() -> bool:
    """Memeriksa apakah sudah ada minimal satu akun admin di database."""
    db = get_db()
    row = db.execute("SELECT COUNT(*) AS cnt FROM admins").fetchone()
    return row["cnt"] > 0


def create_or_update_admin(username: str, password: str) -> dict:
    """Membuat akun admin baru atau memperbarui password jika username sudah ada."""
    clean_username = username.strip()
    if not clean_username:
        raise ValueError("Username tidak boleh kosong.")
    if len(password) < 6:
        raise ValueError("Password minimal harus 6 karakter.")

    db = get_db()
    password_hash = generate_password_hash(password)
    existing = get_admin_by_username(clean_username)
    if existing is None:
        db.execute(
            "INSERT INTO admins (username, password_hash, created_at) VALUES (?, ?, ?)",
            (clean_username, password_hash, utc_now_iso()),
        )
        action = "created"
    else:
        db.execute(
            "UPDATE admins SET password_hash = ? WHERE id = ?",
            (password_hash, existing["id"]),
        )
        action = "updated"
    db.commit()
    return {"username": clean_username, "action": action}


def ensure_default_admin(app) -> None:
    """Membuat akun admin default dari konfigurasi jika tabel admins masih kosong."""
    with app.app_context():
        if not admin_exists():
            create_or_update_admin(
                app.config["ADMIN_USERNAME"],
                app.config["ADMIN_PASSWORD"],
            )


def verify_admin_credentials(username: str, password: str) -> Optional[dict]:
    """Memverifikasi username dan password admin."""
    admin = get_admin_by_username(username)
    if admin is None:
        return None
    if not check_password_hash(admin["password_hash"], password):
        return None
    return {"id": admin["id"], "username": admin["username"]}


def get_csrf_token() -> str:
    """Menghasilkan atau mengambil CSRF token dari session."""
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)
    return session["csrf_token"]


def validate_csrf_token() -> bool:
    """Memvalidasi CSRF token dari header X-CSRF-Token atau form field csrf_token."""
    expected = session.get("csrf_token")
    if not expected:
        return False
    provided = request.headers.get("X-CSRF-Token") or request.form.get("csrf_token", "")
    return hmac.compare_digest(str(expected), str(provided))


def login_required(view_func):
    """Decorator untuk melindungi route halaman dan API administrator."""

    @wraps(view_func)
    def wrapped_view(*args, **kwargs):
        if "admin_id" not in session:
            if request.path.startswith("/api/"):
                return jsonify({"error": "Autentikasi diperlukan."}), 401
            return redirect(url_for("auth.login", next=request.path))
        return view_func(*args, **kwargs)

    return wrapped_view


def csrf_protected(view_func):
    """Decorator untuk memvalidasi CSRF token pada endpoint pengubah data admin."""

    @wraps(view_func)
    def wrapped_view(*args, **kwargs):
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            if not validate_csrf_token():
                if request.path.startswith("/api/"):
                    return jsonify({"error": "CSRF token tidak valid atau hilang."}), 403
                return jsonify({"error": "CSRF token tidak valid."}), 403
        return view_func(*args, **kwargs)

    return wrapped_view


def device_api_required(view_func):
    """Decorator untuk memvalidasi X-API-Key dan X-Device-ID dari perangkat ESP32-CAM."""

    @wraps(view_func)
    def wrapped_view(*args, **kwargs):
        api_key = request.headers.get("X-API-Key", "")
        device_id = request.headers.get("X-Device-ID", "").strip()

        expected_key = current_app.config["DEVICE_API_KEY"]
        if not api_key or not hmac.compare_digest(api_key, expected_key):
            return jsonify({"error": "API key perangkat tidak valid."}), 401

        if not device_id:
            return jsonify({"error": "Header X-Device-ID wajib disertakan."}), 400

        db = get_db()
        device = db.execute(
            "SELECT device_id FROM devices WHERE device_id = ?",
            (device_id,),
        ).fetchone()
        if device is None:
            return jsonify({"error": f"Device ID '{device_id}' tidak terdaftar."}), 403

        return view_func(*args, **kwargs)

    return wrapped_view
