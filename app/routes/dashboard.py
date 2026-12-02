from pathlib import Path

from flask import Blueprint, abort, render_template, request, send_file

from app.services.auth_service import login_required
from app.services.device_service import get_primary_device
from app.services.photo_service import (
    get_dashboard_statistics,
    get_photo_by_id,
    list_photos,
)
from app.services.storage_service import get_storage_overview

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.route("/")
@login_required
def index():
    """Halaman Dashboard utama IoT Visitor Monitoring."""
    stats = get_dashboard_statistics()
    device = get_primary_device()
    return render_template(
        "dashboard.html",
        active_page="dashboard",
        page_title="Dashboard",
        stats=stats,
        device=device,
    )


@dashboard_bp.route("/live")
@login_required
def live_camera():
    """Halaman Live Camera streaming MJPEG ESP32-CAM."""
    device = get_primary_device()
    return render_template(
        "live.html",
        active_page="live",
        page_title="Live Camera",
        device=device,
    )


@dashboard_bp.route("/history")
@login_required
def history():
    """Halaman Riwayat Pengunjung dengan filter, pengurutan, dan pagination."""
    date_filter = request.args.get("date", "").strip() or None
    sort_order = request.args.get("sort", "newest").strip()
    try:
        page = int(request.args.get("page", 1))
    except ValueError:
        page = 1

    try:
        data = list_photos(
            date_filter=date_filter,
            sort_order=sort_order,
            page=page,
            per_page=12,
        )
        filter_error = None
    except ValueError as exc:
        data = list_photos(date_filter=None, sort_order=sort_order, page=1, per_page=12)
        filter_error = str(exc)

    return render_template(
        "history.html",
        active_page="history",
        page_title="Riwayat Pengunjung",
        photos=data["items"],
        pagination=data["pagination"],
        filters=data["filters"],
        filter_error=filter_error,
    )


@dashboard_bp.route("/storage")
@login_required
def storage():
    """Halaman Storage Management dan pengaturan auto-delete."""
    overview = get_storage_overview()
    return render_template(
        "storage.html",
        active_page="storage",
        page_title="Storage Management",
        storage=overview,
    )


@dashboard_bp.route("/settings")
@login_required
def settings():
    """Halaman Pengaturan Perangkat ESP32-CAM."""
    device = get_primary_device()
    base_url = request.host_url.rstrip("/")
    return render_template(
        "settings.html",
        active_page="settings",
        page_title="Pengaturan Perangkat",
        device=device,
        api_base_url=base_url,
    )


@dashboard_bp.route("/photos/<int:photo_id>/file")
@login_required
def serve_photo_file(photo_id: int):
    """Menyajikan file JPEG pengunjung secara aman (wajib login)."""
    photo = get_photo_by_id(photo_id)
    if photo is None:
        abort(404)
    file_path = Path(photo["absolute_path"])
    if not file_path.exists():
        abort(404)
    return send_file(file_path, mimetype="image/jpeg")


@dashboard_bp.route("/photos/<int:photo_id>/download")
@login_required
def download_photo_file(photo_id: int):
    """Mengunduh file JPEG pengunjung (wajib login)."""
    photo = get_photo_by_id(photo_id)
    if photo is None:
        abort(404)
    file_path = Path(photo["absolute_path"])
    if not file_path.exists():
        abort(404)
    return send_file(
        file_path,
        mimetype="image/jpeg",
        as_attachment=True,
        download_name=photo["filename"],
    )
