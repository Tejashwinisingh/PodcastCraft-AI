from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from services import database
from repositories.job_repository import JobRepository

with TemporaryDirectory() as directory:

    db_path = Path(directory) / "test.db"

    with patch.object(database, "DB_PATH", db_path):

        database.initialize_database()
        database.initialize_database()

        repo = JobRepository()

        for mode in ["male", "female", "dual"]:

            job = repo.create_job(
                document_name="test.txt",
                file_path="test.txt",
                user_prompt="Explain Python.",
                requested_duration=1,
                voice_mode=mode
            )

            assert job["voice_mode"] == mode
            assert job["status"] == "QUEUED"

            saved = repo.get_job(job["id"])

            assert saved["voice_mode"] == mode

            print(f"PASS: {mode} stored correctly")

        default_job = repo.create_job(
            document_name="test.txt",
            file_path="test.txt",
            user_prompt="Explain Python.",
            requested_duration=1
        )

        assert default_job["voice_mode"] == "dual"

        print("PASS: Default voice mode")

        try:
            repo.create_job(
                document_name="test.txt",
                file_path="test.txt",
                user_prompt="Explain Python.",
                requested_duration=1,
                voice_mode="invalid"
            )
        except ValueError:
            print("PASS: Invalid voice rejected")
        else:
            raise AssertionError("Invalid voice accepted")

        claimed = repo.claim_next_job()

        assert claimed["voice_mode"] == "male"
        assert claimed["status"] == "PROCESSING"

        print("PASS: Worker queue preserves voice mode")

print("\nAll voice database tests passed.")
