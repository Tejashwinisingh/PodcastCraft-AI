from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
from time import sleep, monotonic

import services.database as database

from repositories.job_repository import JobRepository
from repositories.podcast_repository import PodcastRepository

from workers.podcast_worker import PodcastWorker


class MockSupervisor:

    def __init__(self, directory):

        self.directory = Path(directory)
        self.progress_stages = []

    def run(
        self,
        file_path,
        user_prompt,
        duration,
        document_id=None,
        voice_mode="dual",
        progress_callback=None
    ):

        self.document_id = document_id

        if progress_callback is not None:
            progress_callback({"stage": "RESEARCH"})
            self.progress_stages.append("RESEARCH")

        if user_prompt == "FAIL":

            raise RuntimeError(
                "Simulated agent failure."
            )

        if user_prompt == "REVIEW":

            return {
                "status": "REVIEW_REQUIRED",
                "issues": [
                    "Unsupported factual claim."
                ]
            }

        podcast_id = str(uuid4())

        audio_path = (
            self.directory / f"{podcast_id}.mp3"
        )

        audio_path.write_bytes(b"mock audio")

        return {
            "status": "COMPLETED",
            "document_id": str(uuid4()),
            "document_name": "sample.pdf",
            "requested_duration": duration,
            "total_pages": 1,
            "total_chunks": 1,
            "research_notes": "Test research notes.",
            "script": {
                "title": "Test Podcast",
                "dialogue": [
                    {
                        "speaker": "Alex",
                        "text": "Welcome."
                    },
                    {
                        "speaker": "Sarah",
                        "text": "Thank you."
                    }
                ]
            },
            "audio": {
                "job_id": podcast_id,
                "mp3_path": str(audio_path),
                "total_segments": 2,
                "timeline": {
                    "sample_rate": 24000,
                    "total_samples": 48000,
                    "segments": [
                        {
                            "speaker": "Alex",
                            "start_sample": 0,
                            "end_sample": 24000,
                        },
                        {
                            "speaker": "Sarah",
                            "start_sample": 24000,
                            "end_sample": 48000,
                        },
                    ],
                },
            },
            "audio_duration_report": {
                "actual_seconds": 60,
                "within_range": True
            },
            "execution_time": 1.5
        }


def main():

    original_db_path = database.DB_PATH

    try:

        with TemporaryDirectory() as temp_dir:

            directory = Path(temp_dir)

            database.DB_PATH = (
                directory / "test.db"
            )

            database.initialize_database()

            job_repository = JobRepository()

            podcast_repository = PodcastRepository()

            sample_pdf = directory / "sample.pdf"

            sample_pdf.write_bytes(b"%PDF-1.4")

            supervisor = MockSupervisor(directory)

            worker = PodcastWorker(
                supervisor=supervisor,
                poll_interval=0.1
            )

            def create_job(prompt):

                return job_repository.create_job(
                    document_name="sample.pdf",
                    file_path=str(sample_pdf),
                    user_prompt=prompt,
                    requested_duration=1
                )

            # Test 1: Successful job

            job = create_job("Generate podcast.")

            assert worker.process_next_job()

            completed = job_repository.get_job(
                job["id"]
            )

            assert completed["status"] == "COMPLETED"
            assert supervisor.document_id == job["id"]
            assert "RESEARCH" in supervisor.progress_stages

            print("[PASS] Background job execution")

            # Test 2: Podcast persistence

            podcast = podcast_repository.get_by_job_id(
                job["id"]
            )

            assert podcast is not None

            assert podcast["title"] == "Test Podcast"

            print("[PASS] Podcast persistence")

            # Test 3: Failed job

            failed_job = create_job("FAIL")

            worker.process_next_job()

            failed = job_repository.get_job(
                failed_job["id"]
            )

            assert failed["status"] == "FAILED"

            print("[PASS] Failed job handling")

            # Test 4: Human review

            review_job = create_job("REVIEW")

            worker.process_next_job()

            review = job_repository.get_job(
                review_job["id"]
            )

            assert review["status"] == (
                "REVIEW_REQUIRED"
            )

            print("[PASS] Human review handling")

            # Test 5: Empty queue

            assert worker.process_next_job() is False

            print("[PASS] Empty queue handling")

            # Test 6: Actual background thread

            threaded_job = create_job(
                "Background thread test."
            )

            worker.start()

            try:

                deadline = monotonic() + 5

                while monotonic() < deadline:

                    current = job_repository.get_job(
                        threaded_job["id"]
                    )

                    if current["status"] == "COMPLETED":

                        break

                    sleep(0.1)

                assert current["status"] == "COMPLETED"

                print("[PASS] Background thread execution")

            finally:

                worker.stop()

            assert not worker.is_running()

            print("[PASS] Graceful worker shutdown")

            assert podcast_repository.count_podcasts() == 2

            print("[PASS] Completed podcast count")

            print("\nAll Background Worker tests passed.")

    finally:

        database.DB_PATH = original_db_path


if __name__ == "__main__":

    main()
