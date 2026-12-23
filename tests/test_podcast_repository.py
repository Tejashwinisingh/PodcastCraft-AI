from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import services.database as database

from repositories.job_repository import JobRepository
from repositories.podcast_repository import PodcastRepository


def main():

    original_db_path = database.DB_PATH

    try:

        with TemporaryDirectory() as temp_dir:

            database.DB_PATH = (
                Path(temp_dir) / "test.db"
            )

            database.initialize_database()

            repository = PodcastRepository()

            job_repository = JobRepository()

            job = job_repository.create_job(
                document_name="agentic_ai.pdf",
                file_path="uploads/sample.pdf",
                user_prompt="Explain Agentic AI.",
                requested_duration=6
            )

            podcast_id = str(uuid4())

            result = {
                "status": "COMPLETED",
                "document_id": str(uuid4()),
                "document_name": "agentic_ai.pdf",
                "total_pages": 5,
                "total_chunks": 10,
                "requested_duration": 6,
                "research_notes": (
                    "Agentic AI uses planning and tools."
                ),
                "script": {
                    "title": "Understanding Agentic AI",
                    "dialogue": [
                        {
                            "speaker": "Alex",
                            "text": "Welcome to our podcast."
                        },
                        {
                            "speaker": "Sarah",
                            "text": "Today we discuss Agentic AI."
                        }
                    ]
                },
                "duration_report": {
                    "verified": {
                        "actual_words": 741,
                        "within_range": True
                    }
                },
                "audio_duration_report": {
                    "actual_seconds": 348.5,
                    "within_range": True
                },
                "duration_warning": None,
                "audio_duration_warning": None,
                "audio": {
                    "job_id": podcast_id,
                    "mp3_path": (
                        f"outputs/{podcast_id}/podcast.mp3"
                    ),
                    "total_segments": 2
                },
                "execution_time": 150.5
            }

            # Test 1: Save podcast

            saved = repository.save_podcast(
                result=result,
                job_id=job["id"]
            )

            assert saved["id"] == podcast_id

            assert saved["status"] == "COMPLETED"

            print("[PASS] Podcast storage")

            # Test 2: Retrieve podcast

            retrieved = repository.get_podcast(
                podcast_id
            )

            assert retrieved["title"] == (
                "Understanding Agentic AI"
            )

            print("[PASS] Podcast retrieval")

            # Test 3: JSON deserialization

            assert isinstance(
                retrieved["script"],
                dict
            )

            assert len(
                retrieved["script"]["dialogue"]
            ) == 2

            print("[PASS] Transcript deserialization")

            # Test 4: Duration reports

            assert retrieved[
                "actual_duration_seconds"
            ] == 348.5

            assert retrieved[
                "audio_duration_report"
            ]["within_range"] is True

            print("[PASS] Duration report storage")

            # Test 5: Job relationship

            linked = repository.get_by_job_id(
                job["id"]
            )

            assert linked["id"] == podcast_id

            print("[PASS] Job relationship")

            # Test 6: Frontend compatibility

            assert retrieved["audio"]["job_id"] == (
                podcast_id
            )

            assert retrieved["download_url"] == (
                f"/audio/{podcast_id}"
            )

            print("[PASS] Frontend response compatibility")

            # Test 7: Duplicate protection

            repository.save_podcast(
                result=result,
                job_id=job["id"]
            )

            assert repository.count_podcasts() == 1

            print("[PASS] Duplicate protection")

            # Test 8: Podcast listing

            podcasts = repository.list_podcasts()

            assert len(podcasts) == 1

            print("[PASS] Podcast listing")

            # Test 9: Search

            matches = repository.list_podcasts(
                search="Agentic"
            )

            assert len(matches) == 1

            no_matches = repository.list_podcasts(
                search="Unknown topic"
            )

            assert len(no_matches) == 0

            print("[PASS] Podcast search")

            # Test 10: Reject incomplete podcast

            try:

                repository.save_podcast({
                    "status": "FAILED"
                })

            except ValueError:

                print("[PASS] Incomplete podcast rejection")

            else:

                raise AssertionError(
                    "Incomplete podcast was accepted."
                )

            # Test 11: Delete podcast

            assert repository.delete_podcast(
                podcast_id
            )

            assert repository.get_podcast(
                podcast_id
            ) is None

            assert repository.count_podcasts() == 0

            print("[PASS] Podcast deletion")

            print(
                "\nAll Podcast Repository tests passed."
            )

    finally:

        database.DB_PATH = original_db_path


if __name__ == "__main__":

    main()