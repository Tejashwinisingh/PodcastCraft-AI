from services.media_cleanup_service import MediaCleanupService
from services.media_storage_service import MediaStorageService
import json

from threading import Thread, Event
from pathlib import Path
from contextlib import closing

from services.database import get_connection
from services.logger import log_event

from repositories.job_repository import JobRepository
from repositories.podcast_repository import PodcastRepository
from services.resource_scheduler import acquire_resource_slot


class PodcastWorker:

    def __init__(
        self,
        supervisor,
        poll_interval=2
    ):

        self.supervisor = supervisor

        self.job_repository = JobRepository()

        self.podcast_repository = PodcastRepository()

        self.poll_interval = poll_interval

        self.stop_event = Event()

        self.thread = None

    def start(self):

        if self.thread and self.thread.is_alive():

            return

        self.stop_event.clear()

        self.thread = Thread(
            target=self.run_loop,
            name="podcast-worker",
            daemon=True
        )

        self.thread.start()

        print("[Worker] Background worker started.")

    def stop(self, timeout=None):

        self.stop_event.set()

        if self.thread:

            self.thread.join(timeout=timeout)

        return not self.is_running()

    def is_running(self):

        return (
            self.thread is not None
            and self.thread.is_alive()
        )

    def run_loop(self):

        while not self.stop_event.is_set():

            try:

                processed = self.process_next_job()

                if not processed:

                    self.stop_event.wait(
                        self.poll_interval
                    )

            except Exception as error:

                log_event(
                    agent="Background Worker",
                    event="Worker loop error",
                    status="FAILED",
                    document_id=None,
                    error=str(error)
                )

                self.stop_event.wait(
                    self.poll_interval
                )

        print("[Worker] Background worker stopped.")

    def process_next_job(self):
        lease, reason = acquire_resource_slot(require_gpu=True)
        if lease is None:
            self.job_repository.update_queued_stage(reason)
            log_event(
                agent="Resource Scheduler",
                event="Podcast generation deferred",
                status="QUEUED",
                document_id=None,
                error=reason,
            )
            return False

        with lease:
            job = self.job_repository.claim_next_job()
            if job is None:
                return False
            self.process_job(job)
            return True

    def process_job(self, job):

        job_id = job["id"]

        file_path = Path(job["file_path"])

        print(f"[Worker] Processing job: {job_id}")

        try:

            if not file_path.is_file():

                raise FileNotFoundError(
                    "Uploaded document not found."
                )

            self.job_repository.update_stage(
                job_id,
                "PIPELINE_EXECUTION"
            )

            log_event(
                agent="Background Worker",
                event="Job processing started",
                status="STARTED",
                document_id=None,
                job_id=job_id
            )

            def report_progress(event):
                stage = event.get("stage")
                if isinstance(stage, str) and stage:
                    self.job_repository.update_stage(job_id, stage)

            result = self.supervisor.run(
                file_path=str(file_path),
                user_prompt=job["user_prompt"],
                duration=job["requested_duration"],
                document_id=job_id,
                voice_mode=job["voice_mode"],
                progress_callback=report_progress
            )

            result["document_name"] = (
                job["document_name"]
            )

            status = result.get("status")

            if status == "COMPLETED":

                self.complete_job(
                    job_id,
                    result
                )

            elif status == "REVIEW_REQUIRED":

                self.job_repository.finish_job(
                    job_id=job_id,
                    status="REVIEW_REQUIRED",
                    result=result
                )

            else:

                self.job_repository.finish_job(
                    job_id=job_id,
                    status="FAILED",
                    result=result,
                    error=result.get(
                        "error",
                        "Podcast generation failed."
                    )
                )

            log_event(
                agent="Background Worker",
                event="Job processing finished",
                status=status or "FAILED",
                document_id=result.get("document_id"),
                job_id=job_id
            )

        except Exception as error:

            self.job_repository.finish_job(
                job_id=job_id,
                status="FAILED",
                error=str(error)
            )

            log_event(
                agent="Background Worker",
                event="Job execution failed",
                status="FAILED",
                document_id=None,
                job_id=job_id,
                error=str(error)
            )

    def complete_job(self, job_id, result):

        audio = result["audio"]

        script = result["script"]

        podcast_id = audio["job_id"]

        audio_path = Path(audio["mp3_path"])

        if not audio_path.is_file():

            raise FileNotFoundError(
                "Generated MP3 file not found."
            )

        audio_report = (
            result.get("audio_duration_report") or {}
        )

        timestamp = self.job_repository.timestamp()

        result["download_url"] = (
            f"/audio/{podcast_id}"
        )

        with closing(get_connection()) as connection:

            with connection:

                connection.execute("BEGIN IMMEDIATE")

                connection.execute("""
                    INSERT INTO podcasts (
                        id,
                        job_id,
                        document_id,
                        title,
                        document_name,
                        script,
                        research_notes,
                        audio_path,
                        total_pages,
                        total_chunks,
                        total_segments,
                        execution_time,
                        status,
                        created_at,
                        requested_duration,
                        actual_duration_seconds,
                        duration_report,
                        audio_duration_report,
                        duration_warning,
                        audio_duration_warning
                    )
                    VALUES (
                        ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                        ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                    )
                """, (
                    podcast_id,
                    job_id,
                    result.get("document_id"),
                    script["title"],
                    result.get("document_name"),
                    json.dumps(script, ensure_ascii=False),
                    result.get("research_notes"),
                    str(audio_path),
                    result.get("total_pages", 0),
                    result.get("total_chunks", 0),
                    audio.get("total_segments", 0),
                    result.get("execution_time", 0),
                    "COMPLETED",
                    timestamp,
                    result.get("requested_duration"),
                    audio_report.get("actual_seconds"),
                    json.dumps(
                        result.get("duration_report")
                    ),
                    json.dumps(
                        result.get("audio_duration_report")
                    ),
                    result.get("duration_warning"),
                    result.get("audio_duration_warning")
                ))



                timeline = audio.get("timeline")

                if timeline is None:
                    raise ValueError("Speaker timeline missing")

                connection.execute("""
                    INSERT INTO podcast_timelines (
                        podcast_id,
                        sample_rate,
                        total_samples,
                        timeline_json
                    )
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(podcast_id) DO UPDATE SET
                        sample_rate = excluded.sample_rate,
                        total_samples = excluded.total_samples,
                        timeline_json = excluded.timeline_json
                """, (
                    podcast_id,
                    timeline["sample_rate"],
                    timeline["total_samples"],
                    json.dumps(timeline)
                ))

                MediaStorageService.save_media(
                    connection=connection,
                    podcast_id=podcast_id,
                    media_type="audio",
                    file_path=audio_path
                )

                cursor = connection.execute("""
                    UPDATE jobs
                    SET status = 'COMPLETED',
                        current_stage = 'COMPLETED',
                        result = ?,
                        error = NULL,
                        completed_at = ?
                    WHERE id = ?
                    AND status = 'PROCESSING'
                """, (
                    json.dumps(
                        result,
                        ensure_ascii=False
                    ),
                    timestamp,
                    job_id
                ))

                if cursor.rowcount != 1:

                    raise RuntimeError(
                        "Unable to complete background job."
                    )


        try:
            MediaCleanupService.cleanup_audio(podcast_id)
        except Exception as error:
            print(
                "[Media Cleanup] Deferred:",
                type(error).__name__
            )

        print(f"[Worker] Job completed: {job_id}")
