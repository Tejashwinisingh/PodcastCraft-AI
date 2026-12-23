from pathlib import Path
from tempfile import TemporaryDirectory

from concurrent.futures import ThreadPoolExecutor

import services.database as database

from repositories.job_repository import JobRepository


def main():

    original_db_path = database.DB_PATH

    try:

        with TemporaryDirectory() as temp_dir:

            database.DB_PATH = (
                Path(temp_dir) / "test.db"
            )

            database.initialize_database()

            repository = JobRepository()

            # Test 1: Create job

            job = repository.create_job(
                document_name="sample.pdf",
                file_path="uploads/sample.pdf",
                user_prompt="Explain this document.",
                requested_duration=6
            )

            job_id = job["id"]

            assert job["status"] == "QUEUED"

            print("[PASS] Job creation")

            # Test 2: Retrieve job

            retrieved = repository.get_job(job_id)

            assert retrieved["id"] == job_id

            assert retrieved["requested_duration"] == 6

            print("[PASS] Job retrieval")

            # Test 3: Concurrent claiming

            with ThreadPoolExecutor(
                max_workers=2
            ) as executor:

                claims = list(
                    executor.map(
                        lambda _: repository.claim_next_job(),
                        range(2)
                    )
                )

            successful_claims = [
                claim for claim in claims
                if claim is not None
            ]

            assert len(successful_claims) == 1

            assert successful_claims[0]["id"] == job_id

            print("[PASS] Atomic job claiming")

            # Test 4: Stage update

            assert repository.update_stage(
                job_id,
                "SCRIPT_GENERATION"
            )

            updated = repository.get_job(job_id)

            assert updated["current_stage"] == (
                "SCRIPT_GENERATION"
            )

            print("[PASS] Stage update")

            # Test 5: Job completion

            result = {
                "status": "COMPLETED",
                "message": "Test podcast generated."
            }

            assert repository.finish_job(
                job_id=job_id,
                status="COMPLETED",
                result=result
            )

            completed = repository.get_job(job_id)

            assert completed["status"] == "COMPLETED"

            assert completed["result"] == result

            assert completed["completed_at"] is not None

            print("[PASS] Job completion")

            # Test 6: Terminal state protection

            assert not repository.update_stage(
                job_id,
                "VOICE_GENERATION"
            )

            print("[PASS] Terminal state protection")

            # Test 7: Failed job

            failed_job = repository.create_job(
                document_name="invalid.pdf",
                file_path="uploads/invalid.pdf",
                user_prompt="Generate podcast.",
                requested_duration=2
            )

            repository.claim_next_job()

            assert repository.finish_job(
                job_id=failed_job["id"],
                status="FAILED",
                error="Test failure"
            )

            failed = repository.get_job(
                failed_job["id"]
            )

            assert failed["status"] == "FAILED"

            assert failed["error"] == "Test failure"

            print("[PASS] Failed job handling")

            # Test 8: Interrupted job recovery

            interrupted = repository.create_job(
                document_name="recovery.pdf",
                file_path="uploads/recovery.pdf",
                user_prompt="Generate podcast.",
                requested_duration=3
            )

            repository.claim_next_job()

            recovered_count = (
                repository.recover_interrupted_jobs()
            )

            assert recovered_count == 1

            recovered = repository.get_job(
                interrupted["id"]
            )

            assert recovered["status"] == "QUEUED"

            print("[PASS] Interrupted job recovery")

            # Test 9: Job listing

            jobs = repository.list_jobs()

            assert len(jobs) == 3

            print("[PASS] Job listing")

            print(
                "\nAll Job Repository tests passed."
            )

    finally:

        database.DB_PATH = original_db_path


if __name__ == "__main__":

    main()