from services.voice_config_service import VoiceConfigService
import re
import threading
from uuid import uuid4
from time import perf_counter

from agents.document_reader import DocumentReaderAgent
from agents.research_agent import ResearchAgent
from agents.script_writer import ScriptWriterAgent
from agents.fact_checker import FactCheckerAgent
from agents.voice_agent import VoiceAgent

from services.chunking_service import ChunkingService
from services.vector_service import VectorService
from services.duration_optimizer import DurationOptimizer
from services.audio_duration_service import AudioDurationService
from services.logger import log_event
from services.citation_validator import CitationValidator
from backend.schemas import FactCheckResult, PodcastScript


# Progress (%) reported when each stage STARTS.
STAGE_PROGRESS = {
    "DOCUMENT_EXTRACTION": 0,
    "CHUNKING": 8,
    "VECTOR_STORAGE": 12,
    "RESEARCH": 25,
    "SCRIPT_GENERATION": 35,
    "DURATION_OPTIMIZATION": 60,
    "FACT_CHECKING": 65,
    "DURATION_VALIDATION": 85,
    "VOICE_GENERATION": 88,
    "AUDIO_DURATION_VALIDATION": 97,
    "COMPLETED": 100,
}

ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class SupervisorAgent:

    def __init__(self):

        self.document_reader = DocumentReaderAgent()
        self.chunking_service = ChunkingService()
        self.vector_service = VectorService()

        self.research_agent = ResearchAgent(self.vector_service)
        self.script_writer = ScriptWriterAgent()

        self.duration_optimizer = DurationOptimizer()
        self.audio_duration_service = AudioDurationService()

        self.fact_checker = FactCheckerAgent(
            vector_service=self.vector_service
        )

        self.voice_agent = None

        # One TTS job at a time: Kokoro shares 4 GB of VRAM with Ollama.
        self.gpu_lock = threading.Lock()
        self._voice_lock = threading.Lock()
        self._indexed = set()
        self._indexed_lock = threading.Lock()

    # ------------------------------------------------------------------
    # Shared building blocks (used by run() and the n8n endpoints)
    # ------------------------------------------------------------------

    def get_voice_agent(self):

        with self._voice_lock:
            if self.voice_agent is None:
                self.voice_agent = VoiceAgent()
            return self.voice_agent

    def index_document(self, document_id, document):
        """Chunk and embed a document once per server process."""

        with self._indexed_lock:

            if document_id in self._indexed:
                return 0

            chunks = self.chunking_service.create_chunks(document)
            self.vector_service.store_chunks(chunks, document_id)
            self._indexed.add(document_id)

            return len(chunks)

    def optimize_script(self, script, duration):

        optimization = self.duration_optimizer.run(
            script=script,
            duration=duration
        )

        optimized_script = PodcastScript.model_validate(
            optimization["script"]
        ).model_dump()

        return (
            optimized_script,
            optimization["initial_report"],
            optimization["final_report"],
            optimization
        )

    def verify_script(
        self,
        script,
        document,
        document_id,
        progress_callback=None
    ):
        """Dual-model fact check plus page-citation validation."""

        verification = self.fact_checker.run(
            script=script,
            source_text=document["full_text"],
            document_id=document_id,
            progress_callback=progress_callback
        )

        verification = FactCheckResult.model_validate(
            verification
        ).model_dump()

        citation_result = CitationValidator().validate(
            dialogue=verification["corrected_script"]["dialogue"],
            allowed_pages=range(1, document["total_pages"] + 1)
        )

        if not citation_result["approved"]:
            verification["approved"] = False
            verification["issues"].extend(citation_result["issues"])

        if verification["issues"]:
            verification["approved"] = False

        return verification

    def generate_voice(self, script, document_id, duration):
        """Audio generation + real duration check, without a workflow."""

        return self._generate_audio(
            script, document_id, duration, None, {"stage": "VOICE_GENERATION"}
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _progress(callback, document_id, stage, message=None):
        """Report progress without ever breaking the workflow."""

        if callback is None:
            return

        try:
            callback({
                "document_id": document_id,
                "stage": stage,
                "progress": STAGE_PROGRESS.get(stage, 0),
                "message": message or stage.replace("_", " ").title()
            })
        except Exception:
            pass

    @staticmethod
    def _validate_inputs(duration, document_id):

        if type(duration) is not int or duration < 1:
            raise ValueError("Duration must be a positive integer.")

        if not ID_PATTERN.fullmatch(document_id):
            raise ValueError("Invalid document_id.")

    @staticmethod
    def _failure(document_id, stage, error, start_time):

        log_event(
            agent="Supervisor",
            event="Workflow failed",
            status="FAILED",
            document_id=document_id,
            failed_stage=stage,
            error_type=type(error).__name__,
            execution_time=round(perf_counter() - start_time, 2)
        )

        return {
            "status": "FAILED",
            "document_id": document_id,
            "failed_stage": stage,
            "error": str(error)
        }

    def _validate_final_duration(self, script, duration, document_id):

        stage_time = perf_counter()

        report = self.duration_optimizer.get_duration_report(
            dialogue=script["dialogue"],
            duration=duration
        )

        warning = None

        if not report["within_range"]:
            warning = (
                "Verified script duration is outside "
                "the requested tolerance."
            )

        log_event(
            agent="Duration Optimizer",
            event="Verified script duration validation",
            status="COMPLETED" if report["within_range"] else "WARNING",
            document_id=document_id,
            target_words=report["target_words"],
            actual_words=report["actual_words"],
            estimated_duration=report["estimated_duration"],
            within_range=report["within_range"],
            execution_time=round(perf_counter() - stage_time, 2)
        )

        return report, warning

    def _generate_audio(
        self,
        script,
        document_id,
        duration,
        progress_callback,
        stage_holder,
        overwrite=False
    ):
        """Voice generation + real audio duration validation."""

        stage_holder["stage"] = "VOICE_GENERATION"
        self._progress(
            progress_callback, document_id, "VOICE_GENERATION",
            "Generating audio"
        )

        stage_time = perf_counter()

        with self.gpu_lock:
            voice_agent = self.get_voice_agent()
            try:
                audio_result = voice_agent.run(
                    script,
                    job_id=document_id,
                    overwrite=overwrite
                )
            finally:
                voice_agent.close()

        log_event(
            agent="Voice Agent",
            event="Podcast audio generation",
            status="COMPLETED",
            document_id=document_id,
            job_id=audio_result["job_id"],
            total_segments=audio_result["total_segments"],
            execution_time=round(perf_counter() - stage_time, 2)
        )

        stage_holder["stage"] = "AUDIO_DURATION_VALIDATION"
        self._progress(
            progress_callback, document_id, "AUDIO_DURATION_VALIDATION",
            "Validating audio duration"
        )

        stage_time = perf_counter()
        report = None
        warning = None

        try:

            report = self.audio_duration_service.validate_duration(
                audio_path=audio_result["mp3_path"],
                requested_duration=duration
            )

            if not report["within_range"]:
                warning = (
                    "Actual audio duration is outside "
                    "the requested tolerance."
                )

            log_event(
                agent="Audio Duration Service",
                event="Actual audio duration validation",
                status="COMPLETED" if report["within_range"] else "WARNING",
                document_id=document_id,
                target_seconds=report["target_seconds"],
                actual_seconds=report["actual_seconds"],
                accuracy=report["duration_accuracy_percentage"],
                execution_time=round(perf_counter() - stage_time, 2)
            )

        except Exception as error:

            warning = "Unable to measure actual audio duration."

            log_event(
                agent="Audio Duration Service",
                event="Audio duration measurement failed",
                status="WARNING",
                document_id=document_id,
                error_type=type(error).__name__
            )

        return audio_result, report, warning

    # ------------------------------------------------------------------
    # Main workflow
    # ------------------------------------------------------------------

    def run(
        self,
        file_path,
        user_prompt,
        duration=2,
        document_id=None,
        progress_callback=None,
        voice_mode="dual"
    ):
        """Run the full pipeline.

        document_id: pass the database job ID so every log line, vector
        record and audio folder shares one identifier.
        progress_callback: called with a dict
        {document_id, stage, progress, message} at each stage start.
        """

        document_id = document_id or str(uuid4())
        stage_holder = {"stage": "INITIALIZATION"}
        start_time = perf_counter()

        log_event(
            agent="Supervisor",
            event="Workflow started",
            status="STARTED",
            document_id=document_id,
            requested_duration=duration
        )

        def begin(stage, message=None):
            stage_holder["stage"] = stage
            self._progress(progress_callback, document_id, stage, message)
            return perf_counter()

        try:

            self._validate_inputs(duration, document_id)
            voice_mode = VoiceConfigService.normalize(voice_mode)

            # 1. Document extraction
            stage_time = begin("DOCUMENT_EXTRACTION", "Reading PDF")

            document = self.document_reader.run(file_path)

            log_event(
                agent="Document Reader",
                event="PDF extraction",
                status="COMPLETED",
                document_id=document_id,
                total_pages=document["total_pages"],
                execution_time=round(perf_counter() - stage_time, 2)
            )

            # 2. Chunking
            stage_time = begin("CHUNKING", "Splitting document")

            chunks = self.chunking_service.create_chunks(document)

            log_event(
                agent="Chunking Service",
                event="Document chunking",
                status="COMPLETED",
                document_id=document_id,
                total_chunks=len(chunks),
                execution_time=round(perf_counter() - stage_time, 2)
            )

            # 3. Vector storage
            stage_time = begin("VECTOR_STORAGE", "Creating embeddings")

            self.vector_service.store_chunks(chunks, document_id)

            log_event(
                agent="Vector Service",
                event="Embedding and vector storage",
                status="COMPLETED",
                document_id=document_id,
                execution_time=round(perf_counter() - stage_time, 2)
            )

            # 4. Research
            stage_time = begin("RESEARCH", "Researching document")

            research = self.research_agent.run(
                document_id=document_id,
                user_prompt=user_prompt,
                duration=duration
            )

            log_event(
                agent="Research Agent",
                event="Document research",
                status="COMPLETED",
                document_id=document_id,
                execution_time=round(perf_counter() - stage_time, 2)
            )

            # 5. Script generation
            stage_time = begin("SCRIPT_GENERATION", "Writing script")

            script = self.script_writer.run(
                research_notes=research["research_notes"],
                user_prompt=user_prompt,
                duration=duration,
                voice_mode=voice_mode
            )

            log_event(
                agent="Script Writer",
                event="Podcast script generation",
                status="COMPLETED",
                document_id=document_id,
                dialogue_count=len(script["dialogue"]),
                execution_time=round(perf_counter() - stage_time, 2)
            )

            script = PodcastScript.model_validate(script).model_dump()

            VoiceConfigService.validate_speakers(
                script["dialogue"], voice_mode
            )

            # 6. Duration optimization (before fact checking, so any
            # edits are verified).
            stage_time = begin(
                "DURATION_OPTIMIZATION", "Adjusting script length"
            )

            (
                optimized_script,
                initial_report,
                optimized_report,
                optimization
            ) = self.optimize_script(script, duration)

            VoiceConfigService.validate_speakers(
                optimized_script["dialogue"], voice_mode
            )

            log_event(
                agent="Duration Optimizer",
                event="Podcast duration optimization",
                status=(
                    "COMPLETED" if optimized_report["within_range"]
                    else "WARNING"
                ),
                document_id=document_id,
                requested_duration=duration,
                original_words=initial_report["actual_words"],
                optimized_words=optimized_report["actual_words"],
                target_words=optimized_report["target_words"],
                estimated_duration=optimized_report["estimated_duration"],
                within_range=optimized_report["within_range"],
                modified=optimization["modified"],
                execution_time=round(perf_counter() - stage_time, 2)
            )

            # 7. Fact checking
            stage_time = begin("FACT_CHECKING", "Verifying facts")

            verification = self.verify_script(
                optimized_script,
                document,
                document_id,
                progress_callback=progress_callback
            )

            if not verification["approved"]:

                log_event(
                    agent="Fact Checker",
                    event="Script verification",
                    status="REVIEW_REQUIRED",
                    document_id=document_id,
                    issue_count=len(verification["issues"]),
                    execution_time=round(perf_counter() - stage_time, 2)
                )

                log_event(
                    agent="Supervisor",
                    event="Workflow awaiting human review",
                    status="REVIEW_REQUIRED",
                    document_id=document_id,
                    execution_time=round(perf_counter() - start_time, 2)
                )

                return {
                    "status": "REVIEW_REQUIRED",
                    "document_id": document_id,
                    "document_name": document["file_name"],
                    "total_pages": document["total_pages"],
                    "requested_duration": duration,
                "voice_mode": voice_mode,
                    "issues": verification["issues"],
                    "research_notes": research["research_notes"],
                    "original_script": script,
                    "optimized_script": optimized_script,
                    "suggested_script": verification["corrected_script"],
                    "duration_report": {
                        "initial": initial_report,
                        "optimized": optimized_report
                    }
                }

            verified_script = verification["corrected_script"]

            VoiceConfigService.validate_speakers(
                verified_script["dialogue"], voice_mode
            )

            log_event(
                agent="Fact Checker",
                event="Script verification",
                status="COMPLETED",
                document_id=document_id,
                approved=True,
                execution_time=round(perf_counter() - stage_time, 2)
            )

            # 8. Verified script duration
            begin("DURATION_VALIDATION", "Checking script duration")

            final_duration_report, duration_warning = (
                self._validate_final_duration(
                    verified_script, duration, document_id
                )
            )

            # 9-10. Voice generation and real audio duration
            audio_result, audio_report, audio_warning = (
                self._generate_audio(
                    verified_script,
                    document_id,
                    duration,
                    progress_callback,
                    stage_holder
                )
            )

            # 11. Completion
            execution_time = round(perf_counter() - start_time, 2)

            self._progress(
                progress_callback, document_id, "COMPLETED",
                "Podcast ready"
            )

            log_event(
                agent="Supervisor",
                event="Workflow completed",
                status="COMPLETED",
                document_id=document_id,
                requested_duration=duration,
                estimated_duration=final_duration_report[
                    "estimated_duration"
                ],
                duration_within_range=final_duration_report[
                    "within_range"
                ],
                execution_time=execution_time
            )

            return {
                "status": "COMPLETED",
                "document_id": document_id,
                "document_name": document["file_name"],
                "total_pages": document["total_pages"],
                "total_chunks": len(chunks),
                "requested_duration": duration,
                "voice_mode": voice_mode,
                "research_notes": research["research_notes"],
                "script": verified_script,
                "fact_check": {
                    "approved": True,
                    "issues": [],
                    "method": "DUAL_MODEL"
                },
                "duration_report": {
                    "initial": initial_report,
                    "optimized": optimized_report,
                    "verified": final_duration_report
                },
                "duration_warning": duration_warning,
                "audio_duration_report": audio_report,
                "audio_duration_warning": audio_warning,
                "audio": audio_result,
                "execution_time": execution_time
            }

        except Exception as error:

            return self._failure(
                document_id, stage_holder["stage"], error, start_time
            )

    # ------------------------------------------------------------------
    # Human review resume
    # ------------------------------------------------------------------

    def finalize_approved_script(
        self,
        document_id,
        script,
        duration,
        document_name=None,
        progress_callback=None,
        voice_mode="dual"
    ):
        """Continue a REVIEW_REQUIRED job after a human approves a script.

        Skips automated fact checking (the human is the authority) and
        records the approval method so the audit trail stays honest.
        """

        stage_holder = {"stage": "INITIALIZATION"}
        start_time = perf_counter()

        log_event(
            agent="Supervisor",
            event="Human-approved workflow resumed",
            status="STARTED",
            document_id=document_id,
            requested_duration=duration
        )

        try:

            self._validate_inputs(duration, document_id)
            voice_mode = VoiceConfigService.normalize(voice_mode)

            approved_script = PodcastScript.model_validate(
                script
            ).model_dump()

            VoiceConfigService.validate_speakers(
                approved_script["dialogue"], voice_mode
            )

            if any(
                not e["text"].strip()
                for e in approved_script["dialogue"]
            ):
                raise ValueError("Dialogue text cannot be empty.")

            stage_holder["stage"] = "DURATION_VALIDATION"

            duration_report, duration_warning = (
                self._validate_final_duration(
                    approved_script, duration, document_id
                )
            )

            audio_result, audio_report, audio_warning = (
                self._generate_audio(
                    approved_script,
                    document_id,
                    duration,
                    progress_callback,
                    stage_holder,
                    overwrite=True
                )
            )

            execution_time = round(perf_counter() - start_time, 2)

            self._progress(
                progress_callback, document_id, "COMPLETED",
                "Podcast ready"
            )

            log_event(
                agent="Supervisor",
                event="Human-approved workflow completed",
                status="COMPLETED",
                document_id=document_id,
                execution_time=execution_time
            )

            return {
                "status": "COMPLETED",
                "document_id": document_id,
                "document_name": document_name,
                "requested_duration": duration,
                "voice_mode": voice_mode,
                "script": approved_script,
                "fact_check": {
                    "approved": True,
                    "issues": [],
                    "method": "HUMAN_REVIEW"
                },
                "duration_report": {"verified": duration_report},
                "duration_warning": duration_warning,
                "audio_duration_report": audio_report,
                "audio_duration_warning": audio_warning,
                "audio": audio_result,
                "execution_time": execution_time
            }

        except Exception as error:

            return self._failure(
                document_id, stage_holder["stage"], error, start_time
            )

    def close(self):

        self.vector_service.close()
