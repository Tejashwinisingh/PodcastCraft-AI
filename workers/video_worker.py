import time
import json
import fcntl
import logging
from pathlib import Path
from contextlib import closing

from services.database import ensure_video_job_columns, get_connection
from services.animated_video_service import AnimatedVideoService
from services.resource_scheduler import acquire_resource_slot
from backend import config

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("VideoWorker")


class VideoWorker:

    @staticmethod
    def claim_job():

        with closing(get_connection()) as conn:
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                ensure_video_job_columns(conn)

                job = conn.execute("""
                    SELECT
                        id,
                        podcast_id,
                        COALESCE(studio_mode, 'auto') AS studio_mode,
                        grade_level
                    FROM video_jobs
                    WHERE status = 'QUEUED'
                    ORDER BY created_at
                    LIMIT 1
                """).fetchone()

                if job is None:
                    return None

                conn.execute("""
                    UPDATE video_jobs
                    SET status = 'PROCESSING',
                        current_stage = 'Preparing studio video',
                        started_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                """, (job["id"],))

                return dict(job)

    @staticmethod
    def finish_job(job_id, status, result=None, error=None):

        with closing(get_connection()) as conn:
            with conn:
                conn.execute("""
                    UPDATE video_jobs
                    SET status = ?,
                        current_stage = ?,
                        result = ?,
                        error = ?,
                        completed_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                    AND status = 'PROCESSING'
                """, (
                    status,
                    status,
                    json.dumps(result) if result else None,
                    error,
                    job_id
                ))

    @staticmethod
    def set_stage(job_id, stage):

        with closing(get_connection()) as conn:
            with conn:
                conn.execute("""
                    UPDATE video_jobs
                    SET current_stage = ?
                    WHERE id = ?
                    AND status = 'PROCESSING'
                """, (stage, job_id))

    @staticmethod
    def set_waiting_stage(stage):
        with closing(get_connection()) as conn:
            with conn:
                conn.execute(
                    "UPDATE video_jobs SET current_stage = ? WHERE status = 'QUEUED'",
                    (stage,),
                )

    @classmethod
    def process_job(cls, job):

        logger.info("Processing video job %s", job["id"])
        reported = {"bucket": -1}

        def progress(percent):
            bucket = int(percent) // 10 * 10
            if bucket != reported["bucket"]:
                reported["bucket"] = bucket
                cls.set_stage(
                    job["id"],
                    f"Rendering studio video {bucket}%"
                )

        try:
            result = AnimatedVideoService.generate(
                job["podcast_id"],
                studio_mode=job.get("studio_mode") or "auto",
                grade=job.get("grade_level"),
                progress_callback=progress,
            )

            cls.finish_job(
                job["id"],
                "COMPLETED",
                result=result
            )

            logger.info("Video generation completed")

        except Exception as error:

            logger.exception(
                "Video generation failed: %s",
                type(error).__name__
            )

            cls.finish_job(
                job["id"],
                "FAILED",
                error="Animated video generation failed."
            )

    @classmethod
    def run(cls):

        root = Path(__file__).resolve().parents[1]
        lock_path = root / "data/video_worker.lock"

        with lock_path.open("a") as lock:

            try:
                fcntl.flock(
                    lock,
                    fcntl.LOCK_EX | fcntl.LOCK_NB
                )
            except BlockingIOError:
                raise SystemExit("Video worker already running")

            with closing(get_connection()) as conn:
                with conn:
                    conn.execute("""
                        UPDATE video_jobs
                        SET status = 'FAILED',
                            current_stage = 'FAILED',
                            error = 'Worker interrupted',
                            completed_at = CURRENT_TIMESTAMP
                        WHERE status = 'PROCESSING'
                    """)

            logger.info("Video Worker Started")

            while True:
                lease, reason = acquire_resource_slot(
                    require_gpu=config.ENABLE_MUSETALK or config.ENABLE_WAV2LIP
                )
                if lease is None:
                    logger.warning("Video generation deferred: %s", reason)
                    cls.set_waiting_stage(reason)
                    time.sleep(5)
                    continue

                with lease:
                    job = cls.claim_job()
                    if job:
                        cls.process_job(job)
                        continue
                time.sleep(2)


if __name__ == "__main__":
    VideoWorker.run()
