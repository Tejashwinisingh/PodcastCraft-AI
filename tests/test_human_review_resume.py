import json
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from threading import Lock
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest

import services.database as database
from backend import main
from backend.schemas import HumanReviewApprovalRequest, PodcastScript
from repositories.job_repository import JobRepository
from services.privacy_quarantine_service import PrivacyQuarantineService
from services.script_approval_service import ScriptApprovalService
from agents.supervisor import SupervisorAgent
from agents.voice_agent import VoiceAgent
from repositories.podcast_repository import PodcastRepository
from services.audio_duration_service import AudioDurationService
from services.duration_optimizer import DurationOptimizer
from workers.podcast_worker import PodcastWorker


SCRIPT = {
    "title": "Reviewed lesson",
    "dialogue": [
        {"speaker": "Alex", "text": "The library has 500 books."},
        {"speaker": "Sarah", "text": "It also has computers."},
    ],
}


@pytest.fixture
def repository(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", Path(tmp_path) / "review.db")
    database.initialize_database()
    return JobRepository()


def review_job(repository, *, quarantined=False):
    source_path = database.DB_PATH.parent / "lesson.pdf"
    source_path.write_bytes(b"review fixture")
    job = repository.create_job(
        document_name="lesson.pdf",
        file_path=str(source_path),
        user_prompt="Explain the library document.",
        requested_duration=3,
        voice_mode="dual",
    )
    assert repository.claim_next_job() is not None
    document_id = str(uuid4())
    with database.get_connection() as connection:
        connection.execute(
            "INSERT INTO documents (id, document_name, file_path) "
            "VALUES (?, ?, ?)",
            (document_id, "lesson.pdf", "/tmp/lesson.pdf"),
        )
    result = {
        "status": "REVIEW_REQUIRED",
        "document_id": document_id,
        "document_name": "lesson.pdf",
        "requested_duration": 3,
        "voice_mode": "dual",
        "suggested_script": SCRIPT,
        "privacy_review_required": quarantined,
    }
    assert repository.finish_job(job["id"], "REVIEW_REQUIRED", result=result)
    return job["id"], document_id


def test_review_claim_is_atomic_and_survives_restart(repository):
    job_id, _ = review_job(repository)

    assert repository.claim_human_review(job_id, SCRIPT)
    assert not repository.claim_human_review(job_id, SCRIPT)

    processing = repository.get_job(job_id)
    assert processing["current_stage"] == "HUMAN_REVIEW_APPROVED"
    assert processing["result"]["human_review_script"] == SCRIPT

    assert repository.recover_interrupted_jobs() == 1
    recovered = repository.get_job(job_id)
    assert recovered["status"] == "REVIEW_REQUIRED"
    assert recovered["result"]["human_review_script"] == SCRIPT

    assert repository.claim_human_review(job_id, SCRIPT)
    assert repository.release_human_review(job_id, "retryable failure")
    released = repository.get_job(job_id)
    assert released["status"] == "REVIEW_REQUIRED"
    assert released["result"]["human_review_script"] == SCRIPT


def test_human_approval_is_hash_bound_and_explicit(repository):
    _, document_id = review_job(repository)
    ScriptApprovalService.record_decision(
        document_id=document_id,
        script=SCRIPT,
        decision="APPROVED",
        attempt=1,
        approval_method="HUMAN_REVIEW",
    )

    assert ScriptApprovalService.is_approved(
        document_id, SCRIPT, approval_method="HUMAN_REVIEW"
    )
    assert not ScriptApprovalService.is_approved(
        document_id, SCRIPT, approval_method="FACT_CHECK"
    )

    changed = json.loads(json.dumps(SCRIPT))
    changed["dialogue"][0]["text"] = "The library has 50 books."
    assert not ScriptApprovalService.is_approved(
        document_id, changed, approval_method="HUMAN_REVIEW"
    )


def test_api_approval_resumes_and_completes_job(repository, monkeypatch):
    job_id, document_id = review_job(repository)
    # Reproduce the orphaned document state captured in the production audit.
    with closing(database.get_connection()) as connection:
        connection.execute("DELETE FROM documents WHERE id = ?", (document_id,))
    approved_script = PodcastScript.model_validate(SCRIPT)
    finished = {
        "status": "COMPLETED",
        "document_id": document_id,
        "script": SCRIPT,
        "fact_check": {"approved": True, "method": "HUMAN_REVIEW"},
        "audio": {"job_id": document_id, "total_segments": 2},
    }
    supervisor = SimpleNamespace(
        finalize_approved_script=Mock(return_value=finished)
    )

    def complete_job(claimed_job_id, result):
        assert claimed_job_id == job_id
        assert repository.finish_job(
            claimed_job_id, "COMPLETED", result=result
        )

    worker = SimpleNamespace(complete_job=Mock(side_effect=complete_job))
    monkeypatch.setattr(main, "job_repository", repository)
    monkeypatch.setattr(main.app.state, "supervisor", supervisor, raising=False)
    monkeypatch.setattr(main.app.state, "worker", worker, raising=False)

    result = main.approve_review_required_job(
        UUID(job_id),
        HumanReviewApprovalRequest(script=approved_script),
    )

    assert result["status"] == "COMPLETED"
    assert result["result"]["fact_check"]["method"] == "HUMAN_REVIEW"
    supervisor.finalize_approved_script.assert_called_once()
    worker.complete_job.assert_called_once()
    assert ScriptApprovalService.is_approved(
        document_id, SCRIPT, approval_method="HUMAN_REVIEW"
    )
    with closing(database.get_connection()) as connection:
        assert connection.execute(
            "SELECT 1 FROM documents WHERE id = ?", (document_id,)
        ).fetchone()


def test_human_review_resume_generates_and_persists_real_mp3(
    repository, monkeypatch, tmp_path
):
    job_id, document_id = review_job(repository)

    class TemporaryOutputVoice:
        def __init__(self):
            self.voice = VoiceAgent()

        def run(self, script, job_id, overwrite=False):
            return self.voice.run(
                script,
                output_dir=tmp_path / "audio",
                job_id=job_id,
                overwrite=overwrite,
            )

    supervisor = SupervisorAgent.__new__(SupervisorAgent)
    supervisor.gpu_lock = Lock()
    supervisor._voice_lock = Lock()
    supervisor.voice_agent = TemporaryOutputVoice()
    supervisor.duration_optimizer = DurationOptimizer()
    supervisor.audio_duration_service = AudioDurationService()
    worker = PodcastWorker(supervisor=supervisor)
    monkeypatch.setattr(main, "job_repository", repository)
    monkeypatch.setattr(main.app.state, "supervisor", supervisor, raising=False)
    monkeypatch.setattr(main.app.state, "worker", worker, raising=False)

    approved = main.approve_review_required_job(
        UUID(job_id),
        HumanReviewApprovalRequest(script=SCRIPT),
    )

    assert approved["status"] == "COMPLETED"
    podcast = PodcastRepository().get_by_job_id(job_id)
    assert podcast is not None
    assert podcast["status"] == "COMPLETED"
    assert podcast["audio_available"] is True
    assert podcast["download_url"] == f"/audio/{podcast['id']}"

    with closing(database.get_connection()) as connection:
        media = connection.execute(
            "SELECT file_size, length(media_data) AS stored_size "
            "FROM podcast_media WHERE podcast_id = ? AND media_type = 'audio'",
            (podcast["id"],),
        ).fetchone()

    assert media is not None
    assert media["file_size"] > 1024
    assert media["stored_size"] == media["file_size"]
    assert ScriptApprovalService.is_approved(
        document_id, SCRIPT, approval_method="HUMAN_REVIEW"
    )


def test_privacy_quarantine_cannot_be_human_approved(repository, monkeypatch):
    job_id, document_id = review_job(repository, quarantined=True)
    PrivacyQuarantineService().quarantine(document_id)
    monkeypatch.setattr(main, "job_repository", repository)

    with pytest.raises(main.HTTPException) as error:
        main.approve_review_required_job(
            UUID(job_id),
            HumanReviewApprovalRequest(script=SCRIPT),
        )

    assert error.value.status_code == 403
    assert repository.get_job(job_id)["status"] == "REVIEW_REQUIRED"
