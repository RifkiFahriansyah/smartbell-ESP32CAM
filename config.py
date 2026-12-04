import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


class Config:
    """Konfigurasi utama aplikasi Smartbell Flask."""

    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-insecure-secret-key-change-me")

    # Path database & penyimpanan foto
    DATABASE_PATH = str(
        (BASE_DIR / os.environ.get("DATABASE_PATH", "instance/smartbell.db")).resolve()
    )
    UPLOAD_FOLDER = str(
        (BASE_DIR / os.environ.get("UPLOAD_FOLDER", "storage/uploads")).resolve()
    )
    MAX_UPLOAD_SIZE_BYTES = int(
        os.environ.get("MAX_UPLOAD_SIZE_BYTES", 2 * 1024 * 1024)
    )

    # Konfigurasi perangkat ESP32-CAM
    DEVICE_ID = os.environ.get("DEVICE_ID", "smartbell-001")
    DEVICE_NAME = os.environ.get("DEVICE_NAME", "Smartbell Pintu Utama")
    DEVICE_API_KEY = os.environ.get("DEVICE_API_KEY", "dev-smartbell-api-key")

    # Konfigurasi Streaming Relay Server (smartbell-live)
    LIVE_SERVER_URL = os.environ.get("LIVE_SERVER_URL", "http://localhost:5001").rstrip("/")
    LIVE_SERVER_SECRET = os.environ.get("LIVE_SERVER_SECRET", "change_this_secret")
    LIVE_TOKEN_TTL_SECONDS = int(os.environ.get("LIVE_TOKEN_TTL_SECONDS", 120))
    DEFAULT_STREAM_URL = LIVE_SERVER_URL

    # Admin default (untuk inisialisasi pertama kali)
    ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "admin")
    ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin12345")

    # Zona waktu & kebijakan penyimpanan
    TIMEZONE = os.environ.get("TIMEZONE", "Asia/Jakarta")
    DEFAULT_RETENTION_DAYS = int(os.environ.get("DEFAULT_RETENTION_DAYS", 7))
    ALLOWED_RETENTION_DAYS = (3, 7, 14, 30)
    HEARTBEAT_TIMEOUT_SECONDS = int(
        os.environ.get("HEARTBEAT_TIMEOUT_SECONDS", 90)
    )

    # Keamanan Cookie Session
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "false").lower() == "true"


class TestConfig(Config):
    """Konfigurasi khusus untuk pengujian otomatis (pytest)."""

    TESTING = True
    SECRET_KEY = "test-secret-key"
    DEVICE_ID = "smartbell-test-001"
    DEVICE_NAME = "Smartbell Test"
    DEVICE_API_KEY = "test-device-api-key"
    ADMIN_USERNAME = "testadmin"
    ADMIN_PASSWORD = "testpassword123"
    LIVE_SERVER_URL = "http://localhost:5001"
    LIVE_SERVER_SECRET = "test_live_server_secret"
    LIVE_TOKEN_TTL_SECONDS = 120
