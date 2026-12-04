from flask import Blueprint, jsonify, request

from app.services.auth_service import (
    csrf_protected,
    device_api_required,
    login_required,
)
from app.services.device_service import (
    get_primary_device,
    record_heartbeat,
    update_device_settings,
)
from app.services.live_service import get_live_stream_config
from app.services.photo_service import (
    delete_photo_by_id,
    get_dashboard_statistics,
    get_latest_photo,
    list_photos,
    save_visitor_photo,
    validate_jpeg_payload,
)
from app.services.storage_service import (
    cleanup_expired_photos,
    get_auto_delete_settings,
    get_storage_overview,
    update_auto_delete_settings,
)

api_bp = Blueprint("api", __name__, url_prefix="/api")


# ============================================================================
# ENDPOINT PERANGKAT ESP32-CAM (Dilindungi API Key + Device ID)
# ============================================================================


@api_bp.route("/upload", methods=["POST"])
@device_api_required
def upload_photo():
    """Menerima foto pengunjung raw binary JPEG dari ESP32-CAM."""
    raw_bytes = request.get_data()
    validation_error = validate_jpeg_payload(raw_bytes, request.content_type)
    if validation_error is not None:
        return jsonify({"error": validation_error}), 400

    device_id = request.headers.get("X-Device-ID", "").strip()
    # Perbarui heartbeat otomatis saat perangkat berhasil mengirim foto
    record_heartbeat(device_id)
    photo = save_visitor_photo(raw_bytes, device_id)

    return (
        jsonify(
            {
                "message": "Foto pengunjung berhasil disimpan.",
                "photo": photo,
            }
        ),
        201,
    )


@api_bp.route("/heartbeat", methods=["POST"])
@device_api_required
def device_heartbeat():
    """Memperbarui status online perangkat ESP32-CAM."""
    device_id = request.headers.get("X-Device-ID", "").strip()
    device = record_heartbeat(device_id)
    return jsonify(
        {
            "message": "Heartbeat diterima.",
            "device": device,
        }
    )


# ============================================================================
# ENDPOINT ADMINISTRATOR / DASHBOARD (Dilindungi Session Login + CSRF)
# ============================================================================


@api_bp.route("/photos", methods=["GET"])
@login_required
def api_list_photos():
    """Mengambil riwayat foto pengunjung dengan filter, pengurutan, dan pagination."""
    date_filter = request.args.get("date", "").strip() or None
    sort_order = request.args.get("sort", "newest").strip()
    try:
        page = int(request.args.get("page", 1))
        per_page = int(request.args.get("per_page", 12))
    except ValueError:
        return jsonify({"error": "Parameter page dan per_page harus berupa angka."}), 400

    try:
        data = list_photos(
            date_filter=date_filter,
            sort_order=sort_order,
            page=page,
            per_page=per_page,
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    return jsonify(data)


@api_bp.route("/photos/latest", methods=["GET"])
@login_required
def api_latest_photo():
    """Mengambil foto pengunjung terbaru."""
    latest = get_latest_photo()
    return jsonify({"photo": latest})


@api_bp.route("/photos/<int:photo_id>", methods=["DELETE"])
@login_required
@csrf_protected
def api_delete_photo(photo_id: int):
    """Menghapus foto pengunjung beserta metadatanya."""
    deleted = delete_photo_by_id(photo_id)
    if deleted is None:
        return jsonify({"error": "Foto tidak ditemukan."}), 404
    return jsonify(
        {
            "message": "Foto berhasil dihapus.",
            "deleted": deleted,
        }
    )


@api_bp.route("/statistics", methods=["GET"])
@login_required
def api_statistics():
    """Mengambil statistik dashboard dan data grafik 7 hari."""
    stats = get_dashboard_statistics()
    device = get_primary_device()
    stats["device"] = device
    return jsonify(stats)


@api_bp.route("/device/status", methods=["GET"])
@login_required
def api_device_status():
    """Mengambil status perangkat ESP32-CAM saat ini."""
    device = get_primary_device()
    if device is None:
        return jsonify({"error": "Perangkat tidak ditemukan."}), 404
    return jsonify({"device": device})


@api_bp.route("/device/settings", methods=["PUT", "POST"])
@login_required
@csrf_protected
def api_update_device_settings():
    """Memperbarui pengaturan perangkat (nama, device_id, stream_url)."""
    payload = request.get_json(silent=True) or {}
    name = payload.get("name", "")
    device_id = payload.get("device_id", "")
    stream_url = payload.get("stream_url", "")

    try:
        updated = update_device_settings(
            name=str(name),
            device_id=str(device_id),
            stream_url=str(stream_url) if stream_url else None,
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    return jsonify(
        {
            "message": "Pengaturan perangkat berhasil diperbarui.",
            "device": updated,
        }
    )


@api_bp.route("/live/token", methods=["GET"])
@login_required
def api_live_token():
    """Menerbitkan token akses streaming sementara (HMAC-SHA256) untuk admin terautentikasi."""
    return jsonify(get_live_stream_config())


@api_bp.route("/storage", methods=["GET"])
@login_required
def api_storage():
    """Mengambil informasi penyimpanan dan status auto-delete."""
    return jsonify(get_storage_overview())


@api_bp.route("/storage/auto-delete", methods=["GET"])
@login_required
def api_get_auto_delete():
    """Mengambil pengaturan auto-delete saat ini."""
    return jsonify({"auto_delete": get_auto_delete_settings()})


@api_bp.route("/storage/auto-delete", methods=["PUT", "POST"])
@login_required
@csrf_protected
def api_update_auto_delete():
    """Mengubah pengaturan auto-delete (aktif/nonaktif & durasi hari)."""
    payload = request.get_json(silent=True) or {}
    if "enabled" not in payload or "retention_days" not in payload:
        return jsonify({"error": "Field enabled dan retention_days wajib diisi."}), 400

    enabled = bool(payload["enabled"])
    try:
        retention_days = int(payload["retention_days"])
    except (TypeError, ValueError):
        return jsonify({"error": "retention_days harus berupa angka (3, 7, 14, atau 30)."}), 400

    try:
        updated = update_auto_delete_settings(enabled=enabled, retention_days=retention_days)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    return jsonify(
        {
            "message": "Pengaturan auto-delete berhasil disimpan.",
            "auto_delete": updated,
        }
    )


@api_bp.route("/storage/cleanup", methods=["POST"])
@login_required
@csrf_protected
def api_manual_cleanup():
    """Menjalankan pembersihan foto kedaluwarsa secara manual dari dashboard."""
    result = cleanup_expired_photos(trigger_source="manual", force=True)
    overview = get_storage_overview()
    return jsonify(
        {
            "message": result.get("details", "Pembersihan selesai."),
            "result": result,
            "storage": overview,
        }
    )
