import logging
from zoneinfo import ZoneInfo

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

from app import create_app
from app.services.storage_service import cleanup_expired_photos
from config import Config

logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(levelname)s - %(message)s",
)
logger = logging.getLogger("smartbell.scheduler")


def run_cleanup_job(trigger_source: str = "scheduled") -> None:
    """Menjalankan pembersihan foto kedaluwarsa di luar web request."""
    result = cleanup_expired_photos(
        db_path=Config.DATABASE_PATH,
        upload_folder=Config.UPLOAD_FOLDER,
        trigger_source=trigger_source,
    )
    if result.get("skipped"):
        logger.info("Auto-delete dilewati: %s", result.get("reason"))
    else:
        logger.info(
            "Auto-delete [%s] selesai: %s foto dihapus (%s dibebaskan).",
            trigger_source,
            result.get("deleted_count", 0),
            result.get("freed_formatted", "0 B"),
        )


def main() -> None:
    """Inisialisasi DB, jalankan cleanup awal, lalu jadwalkan setiap 00.00 WIB."""
    # Pastikan skema database sudah siap sebelum scheduler berjalan
    create_app(Config)

    wib_tz = ZoneInfo(Config.TIMEZONE)
    logger.info("Smartbell Background Scheduler dimulai (Zona waktu: %s)", Config.TIMEZONE)

    # Jalankan pengecekan foto kedaluwarsa saat scheduler pertama kali dijalankan
    run_cleanup_job(trigger_source="startup")

    scheduler = BlockingScheduler(timezone=wib_tz)
    scheduler.add_job(
        run_cleanup_job,
        trigger=CronTrigger(hour=0, minute=0, timezone=wib_tz),
        kwargs={"trigger_source": "scheduled"},
        id="smartbell_midnight_cleanup",
        replace_existing=True,
    )

    logger.info("Jadwal harian aktif: setiap pukul 00:00 WIB.")
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("Smartbell Background Scheduler dihentikan.")


if __name__ == "__main__":
    main()
