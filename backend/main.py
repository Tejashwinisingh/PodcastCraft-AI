from typing import Literal
from services.voice_config_service import VoiceConfigService
import asyncio
import hmac
import json
import shutil
import sys
import urllib.request
from contextlib import asynccontextmanager, closing, contextmanager
from pathlib import Path
from threading import Lock
from time import monotonic, sleep
from uuid import UUID, uuid4

from fastapi import (
    Depends,
    FastAPI,
    File,
    Form,
    Header,
    HTTPException,
    Query,
    UploadFile
)
from fastapi.responses import FileResponse
from loguru import logger

from backend import config

from agents.supervisor import SupervisorAgent
from backend.schemas import (
    DocumentReaderRequest,
    FactCheckRequest,
    HumanReviewApprovalRequest,
    ResearchRequest,
    ScriptRequest,
    VoiceRequest
)

from services.database import get_connection, initialize_database
from services.resource_scheduler import (
    ResourceUnavailableError,
    resource_slot_required,
)

from repositories.job_repository import JobRepository
from repositories.podcast_repository import PodcastRepository

from workers.podcast_worker import PodcastWorker


BASE_DIR = Path(__file__).resolve().parent.parent

UPLOAD_DIR = BASE_DIR / "uploads"
OUTPUT_DIR = BASE_DIR / "outputs"

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

MAX_FILE_SIZE = config.MAX_UPLOAD_MB * 1024 * 1024

job_repository = JobRepository()
podcast_repository = PodcastRepository()

# In-flight (agent, document) pairs: stops an n8n retry from starting a
# second copy of work that is still running.
_inflight = set()
_inflight_lock = Lock()


# APPLICATION LIFECYCLE

@asynccontextmanager
async def lifespan(app: FastAPI):

    problems = config.validate_config()

    if problems:
        raise RuntimeError(
            "Invalid configuration: " + " ".join(problems)
        )

    if not config.INTERNAL_API_KEY:
        logger.warning(
            "INTERNAL_API_KEY is not set: n8n endpoints are unauthenticated."
        )

    initialize_database()

    supervisor = SupervisorAgent()

    worker = PodcastWorker(
        supervisor=supervisor,
        poll_interval=2
    )

    app.state.supervisor = supervisor
    app.state.worker = worker

    try:

        recovered = job_repository.recover_interrupted_jobs()

        logger.info("Recovered jobs: {}", recovered)

        worker.start()

        logger.info("PodcastCraft AI backend started.")

        yield

    finally:

        await asyncio.to_thread(worker.stop)

        supervisor.close()

        logger.info("PodcastCraft AI backend stopped.")


app = FastAPI(
    title="PodcastCraft AI",
    description="Multi-Agent Podcast Generation Platform",
    version="2.1.0",
    lifespan=lifespan
)


# SECURITY

def require_internal_key(x_api_key: str | None = Header(default=None)):
    """Protects n8n-only endpoints with a shared secret."""

    expected = config.INTERNAL_API_KEY

    if not expected:
        raise HTTPException(
            status_code=503,
            detail="Internal authentication is not configured."
        )

    if not x_api_key or not hmac.compare_digest(x_api_key, expected):
        raise HTTPException(401, "Invalid or missing API key.")


# RESPONSE HELPERS

def public_result(result):

    if result is None:
        return None

    response = dict(result)

    response.pop("audio_path", None)
    response.pop("error", None)

    if isinstance(response.get("audio"), dict):

        audio = dict(response["audio"])

        audio.pop("mp3_path", None)
        audio.pop("wav_path", None)

        response["audio"] = audio

    return response


def public_job(job):

    response = dict(job)

    response.pop("file_path", None)

    if response.get("error"):

        response["error"] = (
            "Podcast generation failed. "
            "Check the server logs."
        )

    response["result"] = public_result(response.get("result"))

    result = response.get("result")

    if isinstance(result, dict):

        from services.privacy_quarantine_service import (
            PrivacyQuarantineService
        )

        document_id = result.get("document_id")

        quarantined = (
            bool(document_id)
            and PrivacyQuarantineService().is_quarantined(
                document_id
            )
        )

        if quarantined:

            response["status"] = "REVIEW_REQUIRED"
            response["current_stage"] = "REVIEW_REQUIRED"

            response["result"] = {
                "status": "REVIEW_REQUIRED",
                "document_id": document_id,
                "privacy_review_required": True,
                "audio_available": False,
                "audio": None,
                "download_url": None,
                "fact_check": {
                    "approved": False,
                    "method": "PRIVACY_REVALIDATION_REQUIRED"
                }
            }

    return response


# UPLOAD HELPERS

def save_uploaded_document(file, document_id=None):

    from services.upload_validation_service import (
        UploadValidationService
    )

    from services.document_storage_service import (
        DocumentStorageService
    )

    from services.privacy_service import PrivacyService

    content = UploadValidationService().read_upload(file)

    document_name = PrivacyService().sanitize_text(
        Path(file.filename.replace("\\", "/")).name
    )["text"]

    try:

        result = DocumentStorageService(
            UPLOAD_DIR
        ).save_document(
            filename=file.filename,
            content=content,
            document_id=document_id
        )

    except ValueError:

        raise HTTPException(
            400, "Invalid document content."
        ) from None

    except FileExistsError:

        raise HTTPException(
            409, "Document already exists."
        ) from None

    result["document_name"] = document_name

    return result


def submit_job(file, user_prompt, duration, voice_mode="dual"):

    file_path = None

    try:

        prompt = user_prompt.strip()

        if not prompt:
            raise HTTPException(
                400, "Prompt cannot be empty."
            )

        if len(prompt) > config.MAX_PROMPT_CHARS:
            raise HTTPException(
                400,
                f"Prompt is limited to {config.MAX_PROMPT_CHARS} characters."
            )

        stored = save_uploaded_document(file)

        file_path = Path(stored["file_path"])

        return job_repository.create_job(
            document_name=stored["document_name"],
            file_path=str(file_path),
            user_prompt=prompt,
            requested_duration=duration,
            voice_mode=voice_mode
        )

    except Exception:

        if file_path is not None:
            file_path.unlink(missing_ok=True)

        raise

    finally:

        file.file.close()


# ROOT AND HEALTH

@app.get("/")
def root():

    return {
        "project": "PodcastCraft AI",
        "status": "RUNNING",
        "version": app.version
    }


@app.get("/health")
def health():

    with closing(get_connection()) as connection:

        rows = connection.execute("""
            SELECT status, COUNT(*) AS total
            FROM jobs
            GROUP BY status
        """).fetchall()

    counts = {row["status"]: row["total"] for row in rows}

    running = app.state.worker.is_running()

    return {
        "status": "healthy" if running else "degraded",
        "database": "connected",
        "worker_running": running,
        "busy": counts.get("PROCESSING", 0) > 0,
        "queued_jobs": counts.get("QUEUED", 0),
        "processing_jobs": counts.get("PROCESSING", 0)
    }


@app.get("/health/dependencies")
def health_dependencies():
    """Checks the external pieces the pipeline needs (no secrets exposed)."""

    ollama_ok = False
    embedding_model_ok = False

    try:
        with urllib.request.urlopen(
            f"{config.OLLAMA_BASE_URL}/api/tags", timeout=2
        ) as response:
            models = json.load(response).get("models", [])

        ollama_ok = True
        embedding_model_ok = any(
            model.get("name", "").split(":")[0] == config.EMBEDDING_MODEL
            for model in models
        )
    except Exception:
        pass

    torch = sys.modules.get("torch")

    checks = {
        "ollama": ollama_ok,
        "embedding_model": embedding_model_ok,
        "ffmpeg": shutil.which("ffmpeg") is not None,
        "ffprobe": shutil.which("ffprobe") is not None,
        "qdrant_storage": Path(config.QDRANT_PATH).exists(),
        "gemini_key_configured": (
            bool(config.GEMINI_API_KEY)
            if config.LLM_PROVIDER == "gemini" else None
        ),
        # None = torch not loaded yet (Kokoro loads lazily).
        "cuda_available": (
            bool(torch.cuda.is_available()) if torch else None
        )
    }

    failed = [name for name, ok in checks.items() if ok is False]

    return {
        "status": "ok" if not failed else "degraded",
        "provider": config.LLM_PROVIDER,
        "generation_model": config.LLM_MODEL,
        "verification_model": config.VERIFICATION_MODEL,
        "checks": checks,
        "failed": failed
    }


# BACKGROUND JOBS (frontend)

@app.post("/jobs", status_code=202)
def create_job(
    file: UploadFile = File(...),
    user_prompt: str = Form("Explain this document in simple English."),
    duration: int = Form(5, ge=1, le=config.MAX_DURATION_MINUTES),
    voice_mode: Literal["male", "female", "dual"] = Form("dual")
):

    job = submit_job(file, user_prompt, duration, voice_mode)

    return {
        "job_id": job["id"],
        "status": job["status"],
        "message": "Podcast generation job created.",
        "status_url": f"/jobs/{job['id']}"
    }


@app.get("/jobs")
def list_jobs(limit: int = Query(50, ge=1, le=100)):

    jobs = job_repository.list_jobs(limit=limit)

    return {
        "total_returned": len(jobs),
        "jobs": [public_job(job) for job in jobs]
    }


@app.get("/jobs/{job_id}")
def get_job(job_id: UUID):

    job = job_repository.get_job(str(job_id))

    if job is None:
        raise HTTPException(404, "Job not found.")

    return public_job(job)


@app.post("/jobs/{job_id}/review/approve")
def approve_review_required_job(
    job_id: UUID,
    request: HumanReviewApprovalRequest
):
    """Explicitly approve a reviewed script and resume audio generation."""

    key = str(job_id)
    job = job_repository.get_job(key)

    if job is None:
        raise HTTPException(404, "Job not found.")

    if job["status"] != "REVIEW_REQUIRED":
        raise HTTPException(
            409,
            "Only jobs awaiting human review can be approved."
        )

    result = job.get("result") or {}

    if result.get("privacy_review_required"):
        raise HTTPException(
            403,
            "Privacy review must be resolved before script approval."
        )

    document_id = result.get("document_id")

    if not document_id or not result.get("suggested_script"):
        raise HTTPException(
            409,
            "This job does not contain a reviewable script."
        )

    from services.privacy_quarantine_service import (
        PrivacyQuarantineService
    )

    if PrivacyQuarantineService().is_quarantined(document_id):
        raise HTTPException(
            403,
            "Privacy quarantine prevents audio generation."
        )

    # Older job records predate transactional document registration. Restore
    # their FK parent from the still-present uploaded source so a reviewed job
    # remains retryable. New jobs are registered by JobRepository.create_job.
    with closing(get_connection()) as connection:
        document = connection.execute(
            "SELECT 1 FROM documents WHERE id = ?", (str(document_id),)
        ).fetchone()
        if document is None:
            source_path = Path(job.get("file_path") or "")
            if not source_path.is_file():
                raise HTTPException(
                    409,
                    "The source document is unavailable; this review cannot be resumed."
                )
            with connection:
                connection.execute(
                    "INSERT OR IGNORE INTO documents "
                    "(id, document_name, file_path) VALUES (?, ?, ?)",
                    (str(document_id), job["document_name"], str(source_path)),
                )

    script = request.script.model_dump()
    voice_mode = result.get("voice_mode", job.get("voice_mode", "dual"))
    duration = job.get("requested_duration")

    if type(duration) is not int or duration < 1:
        raise HTTPException(409, "The saved job duration is invalid.")

    try:
        VoiceConfigService.validate_speakers(
            script["dialogue"], voice_mode
        )
    except ValueError as error:
        raise HTTPException(422, str(error)) from None

    if not job_repository.claim_human_review(key, script):
        raise HTTPException(
            409,
            "This review job has already been claimed. Refresh its status."
        )

    try:
        supervisor = app.state.supervisor
        worker = app.state.worker

        # Save the explicit, hash-bound decision before audio generation.
        # If generation fails, the approved draft remains recorded and can be
        # safely retried without asking the reviewer to approve it again.
        from services.script_approval_service import ScriptApprovalService
        ScriptApprovalService.record_decision(
            document_id=str(document_id),
            script=script,
            decision="APPROVED",
            attempt=1,
            approval_method="HUMAN_REVIEW"
        )

        completed = supervisor.finalize_approved_script(
            document_id=str(document_id),
            script=script,
            duration=duration,
            document_name=job.get("document_name"),
            voice_mode=voice_mode
        )

        if completed.get("status") != "COMPLETED":
            job_repository.release_human_review(
                key,
                "Human-approved audio generation failed; review can be retried."
            )
            raise HTTPException(
                503,
                "Audio generation failed. The job remains available for review."
            )

        completed["document_name"] = job.get("document_name")
        completed["total_pages"] = result.get("total_pages", 0)
        completed["total_chunks"] = result.get("total_chunks", 0)

        worker.complete_job(key, completed)

    except HTTPException:
        raise
    except Exception as error:
        job_repository.release_human_review(
            key,
            "Human-approved audio generation failed; review can be retried."
        )
        logger.exception("Human review resume failed for {}", key)
        raise HTTPException(
            503,
            "Audio generation failed. The job remains available for review."
        ) from error

    return public_job(job_repository.get_job(key))


# LEGACY GENERATION ENDPOINT
# Preserves compatibility with the existing n8n workflow.
# Note: it holds a worker thread while polling; prefer POST /jobs.

@app.post("/generate")
def generate_podcast(
    file: UploadFile = File(...),
    user_prompt: str = Form("Explain this document in simple English."),
    duration: int = Form(5, ge=1, le=config.MAX_DURATION_MINUTES),
    voice_mode: Literal["male", "female", "dual"] = Form("dual")
):

    job = submit_job(file, user_prompt, duration, voice_mode)

    job_id = job["id"]

    deadline = monotonic() + 840

    while monotonic() < deadline:

        current = job_repository.get_job(job_id)

        status = current["status"]

        if status in {"COMPLETED", "REVIEW_REQUIRED"}:
            return public_result(current["result"])

        if status == "FAILED":
            raise HTTPException(
                status_code=500,
                detail={
                    "message": "Podcast generation failed.",
                    "job_id": job_id
                }
            )

        sleep(2)

    raise HTTPException(
        status_code=504,
        detail={
            "message": (
                "Request timed out. "
                "The background job may still be running."
            ),
            "job_id": job_id,
            "status_url": f"/jobs/{job_id}"
        }
    )


# PODCAST LIBRARY

@app.get("/podcasts")
def list_podcasts(
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    search: str | None = None
):

    podcasts = podcast_repository.list_podcasts(
        limit=limit,
        offset=offset,
        search=search
    )

    return {
        "total": podcast_repository.count_podcasts(),
        "total_returned": len(podcasts),
        "podcasts": [public_result(podcast) for podcast in podcasts]
    }


@app.get("/podcasts/{podcast_id}")
def get_podcast(podcast_id: UUID):

    podcast = podcast_repository.get_podcast(str(podcast_id))

    if podcast is None:
        raise HTTPException(404, "Podcast not found.")

    return public_result(podcast)


@app.delete("/podcasts/{podcast_id}")
def delete_podcast(podcast_id: UUID):

    if not podcast_repository.delete_podcast(str(podcast_id)):
        raise HTTPException(404, "Podcast not found.")

    return {
        "status": "DELETED",
        "podcast_id": str(podcast_id),
        "message": "Podcast removed from library."
    }



def ensure_audio_not_quarantined(audio_id):

    from services.privacy_quarantine_service import (
        PrivacyQuarantineService
    )

    if PrivacyQuarantineService().is_quarantined(audio_id):

        raise HTTPException(
            status_code=403,
            detail="Podcast audio is restricted for privacy review."
        )



from fastapi import Request
from services.media_streaming_service import stream_media


@app.get("/audio/{job_id}")
def download_audio(job_id: UUID, request: Request):

    ensure_audio_not_quarantined(job_id)

    return stream_media(job_id, "audio", request)


@app.get("/video/{podcast_id}")
def download_video(podcast_id: UUID, request: Request):

    ensure_audio_not_quarantined(podcast_id)

    return stream_media(podcast_id, "video", request)


# N8N MULTI-AGENT ENDPOINTS
# Every endpoint is JSON in / JSON out, authenticated with X-API-Key,
# and returns {"status": "COMPLETED", "agent": ..., "document_id": ...}.

internal = [Depends(require_internal_key)]


@contextmanager
def exclusive(agent: str, document_id: str):
    """Reject a duplicate in-flight call (e.g. an n8n timeout retry)."""

    lock_group = (
        "Script Approval"
        if agent in {"Fact Checker", "Voice Agent"}
        else agent
    )

    token = (lock_group, document_id)

    with _inflight_lock:

        if token in _inflight:
            raise HTTPException(
                409,
                f"{agent} is already running for this document."
            )

        _inflight.add(token)

    try:
        yield
    finally:
        with _inflight_lock:
            _inflight.discard(token)


def ensure_not_worker_managed(document_id: str):
    """The background worker owns QUEUED/PROCESSING jobs; n8n must not
    run the same pipeline on them."""

    job = job_repository.get_job(document_id)

    if job is not None and job["status"] in {"QUEUED", "PROCESSING"}:
        raise HTTPException(
            409,
            "This document is being processed by the background worker."
        )


def load_document_row(document_id: str):

    with closing(get_connection()) as connection:
        row = connection.execute(
            "SELECT * FROM documents WHERE id = ?",
            (document_id,)
        ).fetchone()

    if row is None:
        raise HTTPException(404, "Document not found")

    return row


def extract_document(row):

    document = app.state.supervisor.document_reader.run(row["file_path"])

    from services.privacy_service import PrivacyService

    document["file_name"] = PrivacyService().sanitize_text(
        row["document_name"]
    )["text"]

    return document


def run_agent(agent: str, document_id: str, work):
    """Run an agent and map failures to safe HTTP errors."""

    try:

        data = work()

    except HTTPException:
        raise

    except FileExistsError:
        raise HTTPException(409, "Output for this document already exists.")

    except ResourceUnavailableError as error:
        raise HTTPException(503, str(error)) from None

    except (ValueError, FileNotFoundError):
        logger.warning("{} rejected input", agent)
        raise HTTPException(
            422, "Agent could not process the document."
        ) from None

    except Exception as error:
        logger.error(
            "{} failed. Error type: {}",
            agent,
            type(error).__name__
        )
        raise HTTPException(
            500, "Agent processing failed."
        ) from None

    return {
        "status": "COMPLETED",
        "agent": agent,
        "document_id": document_id,
        **data
    }


@app.post("/documents/register", status_code=201, dependencies=internal)
def register_document(file: UploadFile = File(...)):

    document_id = str(uuid4())

    file_path = None

    try:

        stored = save_uploaded_document(
            file,
            document_id=document_id
        )

        file_path = Path(stored["file_path"])

        document_name = stored["document_name"]

        with closing(get_connection()) as connection:

            connection.execute(
                """
                INSERT INTO documents
                (id, document_name, file_path)
                VALUES (?, ?, ?)
                """,
                (
                    document_id,
                    document_name,
                    str(file_path)
                )
            )

            connection.commit()

        return {
            "status": "REGISTERED",
            "document_id": document_id,
            "document_name": document_name,
            "document_type": stored["document_type"]
        }

    except Exception:

        if file_path is not None:
            file_path.unlink(missing_ok=True)

        raise

    finally:

        file.file.close()


@app.post("/agents/document-reader", dependencies=internal)
def execute_document_reader(request: DocumentReaderRequest):

    document_id = str(request.document_id)

    row = load_document_row(document_id)

    def work():
        document = extract_document(row)

        return {
            "document_type": document["document_type"],
            "total_pages": document["total_pages"],
            "pages": [
                {
                    "page_number": page["page_number"],
                    "text": page["text"]
                }
                for page in document["pages"]
            ],
            "full_text": document["full_text"],
            "privacy_report": document["privacy_report"]
        }

    with exclusive("Document Reader", document_id):
        return run_agent(
            "Document Reader",
            document_id,
            work
        )


@app.post("/agents/research", dependencies=internal)
def execute_research(request: ResearchRequest):

    document_id = str(request.document_id)

    ensure_not_worker_managed(document_id)

    row = load_document_row(document_id)

    supervisor = app.state.supervisor

    def work():

        document = extract_document(row)

        newly_indexed = supervisor.index_document(document_id, document)

        research = supervisor.research_agent.run(
            document_id=document_id,
            user_prompt=request.user_prompt,
            duration=request.duration
        )

        return {
            "document_name": document["file_name"],
            "total_pages": document["total_pages"],
            "chunks_indexed": newly_indexed,
            "research_notes": research["research_notes"],
            "source_pages": sorted({
                source["page_number"] for source in research["sources"]
            })
        }

    with exclusive("Research Agent", document_id):
        return run_agent("Research Agent", document_id, work)


@app.post("/agents/script-writer", dependencies=internal)
def execute_script_writer(request: ScriptRequest):

    document_id = str(request.document_id)

    ensure_not_worker_managed(document_id)

    supervisor = app.state.supervisor

    def work():

        script = supervisor.script_writer.run(
            research_notes=request.research_notes,
            user_prompt=request.user_prompt,
            duration=request.duration,
            feedback=request.feedback or None,
            voice_mode=request.voice_mode
        )

        VoiceConfigService.validate_speakers(
            script["dialogue"], request.voice_mode
        )

        optimized, initial, final, optimization = (
            supervisor.optimize_script(script, request.duration)
        )

        VoiceConfigService.validate_speakers(
            optimized["dialogue"], request.voice_mode
        )

        return {
            "script": optimized,
            "duration_report": {"initial": initial, "optimized": final},
            "duration_modified": optimization["modified"]
        }

    with exclusive("Script Writer", document_id):
        return run_agent("Script Writer", document_id, work)


from services.script_approval_service import ScriptApprovalService

from services.podcast_persistence_service import PodcastPersistenceService


@app.post("/agents/fact-checker", dependencies=internal)
def execute_fact_checker(request: FactCheckRequest):
    """Deterministic routing: n8n only needs to switch on `decision`.

    APPROVED     -> continue to /agents/voice
    REVISE       -> call /agents/script-writer with feedback=issues,
                    then check again with attempt + 1
    HUMAN_REVIEW -> attempts exhausted; wait for a person
    """

    document_id = str(request.document_id)

    ensure_not_worker_managed(document_id)

    row = load_document_row(document_id)

    supervisor = app.state.supervisor

    def work():

        document = extract_document(row)

        supervisor.index_document(document_id, document)

        VoiceConfigService.validate_speakers(
            request.script.dialogue, request.voice_mode
        )

        verification = supervisor.verify_script(
            script=request.script.model_dump(),
            document=document,
            document_id=document_id
        )

        if verification["approved"]:
            decision = "APPROVED"
        elif request.attempt < config.MAX_FACT_CHECK_ATTEMPTS:
            decision = "REVISE"
        else:
            decision = "HUMAN_REVIEW"

        original_script = request.script.model_dump()
        verified_script = verification["corrected_script"]

        VoiceConfigService.validate_speakers(
            verified_script["dialogue"], request.voice_mode
        )

        if decision == "APPROVED":
            if (
                ScriptApprovalService.hash_script(original_script)
                != ScriptApprovalService.hash_script(verified_script)
            ):
                ScriptApprovalService.record_decision(
                    document_id=document_id,
                    script=original_script,
                    decision="REVISE",
                    attempt=request.attempt
                )

            ScriptApprovalService.record_decision(
                document_id=document_id,
                script=verified_script,
                decision="APPROVED",
                attempt=request.attempt
            )
        else:
            ScriptApprovalService.record_decision(
                document_id=document_id,
                script=original_script,
                decision=decision,
                attempt=request.attempt
            )

        logger.info(
            "Fact check {} attempt {}/{} -> {}",
            document_id,
            request.attempt,
            config.MAX_FACT_CHECK_ATTEMPTS,
            decision
        )

        return {
            "approved": verification["approved"],
            "decision": decision,
            "attempt": request.attempt,
            "max_attempts": config.MAX_FACT_CHECK_ATTEMPTS,
            "issues": verification["issues"],
            "corrected_script": verification["corrected_script"]
        }

    with exclusive("Fact Checker", document_id):
        return run_agent("Fact Checker", document_id, work)


@app.post("/agents/voice", dependencies=internal)
def execute_voice(request: VoiceRequest):
    """Generates audio for an approved script. Returns 409 if audio for
    this document already exists, so retries cannot overwrite it."""

    document_id = str(request.document_id)

    ensure_audio_not_quarantined(document_id)

    ensure_not_worker_managed(document_id)

    supervisor = app.state.supervisor

    @resource_slot_required(require_gpu=True)
    def work():

        if not ScriptApprovalService.is_approved(
            document_id=document_id,
            script=request.script.model_dump(),
            approval_method=request.approval_method
        ):
            raise HTTPException(
                status_code=403,
                detail="Script approval required."
            )

        VoiceConfigService.validate_speakers(
            request.script.dialogue, request.voice_mode
        )

        audio, report, warning = supervisor.generate_voice(
            script=request.script.model_dump(),
            document_id=document_id,
            duration=request.duration
        )

        persistence = PodcastPersistenceService.save(
            document_id=document_id,
            script=request.script.model_dump(),
            audio=audio,
            duration=request.duration,
            report=report,
            warning=warning,
            approval_method=request.approval_method
        )

        return {
            **persistence,
            "approval_method": request.approval_method,
            "voice_mode": request.voice_mode,
            "audio": public_result({"audio": audio})["audio"],
            "audio_url": f"/audio/{document_id}",
            "audio_duration_report": report,
            "audio_duration_warning": warning
        }

    with exclusive("Voice Agent", document_id):
        return run_agent("Voice Agent", document_id, work)

# PRIVACY PROTECTION API

from backend.schemas import PrivacySanitizeRequest
from services.privacy_service import PrivacyService


@app.post(
    "/privacy/sanitize",
    dependencies=[Depends(require_internal_key)]
)
def sanitize_private_text(request: PrivacySanitizeRequest):

    result = PrivacyService().run(request.text)

    return {
        "status": "SANITIZED",
        "text": result["text"],
        "redactions": result["redactions"],
        "total_redactions": result["total_redactions"]
    }


from services.video_service import VideoService


@app.post("/video/{podcast_id}/generate")
def generate_podcast_video(podcast_id: UUID):

    ensure_audio_not_quarantined(podcast_id)

    try:
        return VideoService.generate_video(str(podcast_id))

    except ResourceUnavailableError as error:
        raise HTTPException(status_code=503, detail=str(error)) from None

    except ValueError:
        raise HTTPException(
            status_code=404,
            detail="Approved audio unavailable."
        )

    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Video generation failed."
        )



from backend.animated_video_api import router as animated_video_router

app.include_router(animated_video_router)
