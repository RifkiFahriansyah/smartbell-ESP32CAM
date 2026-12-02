from urllib.parse import urlparse

from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from app.services.auth_service import (
    csrf_protected,
    get_csrf_token,
    verify_admin_credentials,
)

auth_bp = Blueprint("auth", __name__)


def _is_safe_next_url(target: str) -> bool:
    """Memastikan URL redirect hanya mengarah ke path internal aplikasi."""
    if not target:
        return False
    parsed = urlparse(target)
    return parsed.scheme == "" and parsed.netloc == "" and target.startswith("/")


@auth_bp.route("/login", methods=["GET", "POST"])
@csrf_protected
def login():
    """Halaman login administrator."""
    if "admin_id" in session:
        return redirect(url_for("dashboard.index"))

    # Pastikan CSRF token tersedia di session saat GET
    get_csrf_token()
    error_message = None

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        next_url = request.form.get("next", "")

        admin = verify_admin_credentials(username, password)
        if admin is None:
            error_message = "Username atau password tidak valid."
        else:
            session.clear()
            session["admin_id"] = admin["id"]
            session["admin_username"] = admin["username"]
            get_csrf_token()
            if _is_safe_next_url(next_url):
                return redirect(next_url)
            return redirect(url_for("dashboard.index"))

    return render_template(
        "login.html",
        error_message=error_message,
        next_url=request.args.get("next", ""),
    )


@auth_bp.route("/logout", methods=["POST"])
@csrf_protected
def logout():
    """Mengakhiri session administrator."""
    session.clear()
    flash("Anda telah keluar dari sistem.", "info")
    return redirect(url_for("auth.login"))
