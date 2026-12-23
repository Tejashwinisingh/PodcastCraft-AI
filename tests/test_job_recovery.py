import pytest

from services import database
from repositories.job_repository import JobRepository
from workers.podcast_worker import PodcastWorker
from backend.schemas import JobInterrupted


@pytest.fixture
def repo(tmp_path, monkeypatch):
    # Point every connection at a throwaway database.
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize_database()
    return JobRepository()


def make_job(repo, tmp_path):
    pdf = tmp_path / "sample.pdf"
    pdf.write_bytes(b"%PDF-1.4 test")
    return repo.create_job("sample.pdf", str(pdf), "Explain.", 1)


def test_interrupted_processing_job_is_requeued_on_startup(repo, tmp_path):
    job = make_job(repo, tmp_path)
    claimed = repo.claim_next_job()
    assert claimed["id"] == job["id"]
    assert claimed["status"] == "PROCESSING"

    assert repo.recover_interrupted_jobs() == 1

    recovered = repo.get_job(job["id"])
    assert recovered["status"] == "QUEUED"
    assert recovered["started_at"] is None
    assert repo.claim_next_job()["id"] == job["id"]


def test_finished_jobs_are_not_recovered(repo, tmp_path):
    job = make_job(repo, tmp_path)
    repo.claim_next_job()
    repo.finish_job(job["id"], "COMPLETED", result={"ok": True})

    assert repo.recover_interrupted_jobs() == 0
    assert repo.get_job(job["id"])["status"] == "COMPLETED"


def test_requeue_only_affects_processing_jobs(repo, tmp_path):
    job = make_job(repo, tmp_path)
    assert repo.requeue_job(job["id"]) is False  # still QUEUED


class StoppingSupervisor:
    """Fake supervisor: runs one stage, then shutdown is requested."""

    def __init__(self):
        self.worker = None
        self.job_id = None
        self.stage_seen_in_db = None
        self.document_id_seen = None

    def run(
        self, file_path, user_prompt, duration, document_id=None,
        voice_mode="dual", progress_callback=None
    ):
        self.document_id_seen = document_id
        progress_callback({"stage": "RESEARCH"})
        self.stage_seen_in_db = JobRepository().get_job(self.job_id)["current_stage"]
        self.worker.stop_event.set()
        progress_callback({"stage": "SCRIPT_GENERATION"})  # must raise JobInterrupted
        raise AssertionError("on_stage did not stop the job")


def test_shutdown_between_stages_requeues_instead_of_failing(repo, tmp_path):
    job = make_job(repo, tmp_path)
    supervisor = StoppingSupervisor()
    worker = PodcastWorker(supervisor=supervisor)
    supervisor.worker = worker
    supervisor.job_id = job["id"]

    worker.process_job(worker.job_repository.claim_next_job())

    assert supervisor.stage_seen_in_db == "RESEARCH"
    assert supervisor.document_id_seen == job["id"]
    final = repo.get_job(job["id"])
    assert final["status"] == "QUEUED"
    assert final["error"] is None
