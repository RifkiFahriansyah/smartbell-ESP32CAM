from flask import Flask, jsonify, render_template, request, session

from config import Config
from app.models import close_db, format_bytes, format_wib, init_db
from app.routes.api import api_bp
from app.routes.auth import auth_bp
from app.routes.dashboard import dashboard_bp
from app.services.auth_service import ensure_default_admin, get_csrf_token


def create_app(config_class=Config) -> Flask:
    """Factory function untuk membuat dan mengonfigurasi aplikasi Flask Smartbell."""
    app = Flask(__name__)
    app.config.from_object(config_class)

    # Inisialisasi SQLite & direktori penyimpanan
    init_db(app)
    ensure_default_admin(app)

    # Tutup koneksi database otomatis setiap selesai request
    app.teardown_appcontext(close_db)

    # Registrasi Blueprints
    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(api_bp)

    # Filter & context processor Jinja2
    app.jinja_env.filters["wib"] = format_wib
    app.jinja_env.filters["filesize"] = format_bytes

    @app.context_processor
    def inject_global_template_vars():
        return {
            "csrf_token": get_csrf_token() if "admin_id" in session or request.endpoint == "auth.login" else "",
            "current_admin": session.get("admin_username"),
        }

    @app.errorhandler(404)
    def handle_not_found(error):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Endpoint atau resource tidak ditemukan."}), 404
        return render_template("error.html", code=404, title="Halaman Tidak Ditemukan", message="Halaman yang Anda cari tidak tersedia."), 404

    @app.errorhandler(500)
    def handle_server_error(error):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Terjadi kesalahan internal pada server."}), 500
        return render_template("error.html", code=500, title="Kesalahan Server", message="Terjadi kesalahan internal. Silakan coba beberapa saat lagi."), 500

    return app
