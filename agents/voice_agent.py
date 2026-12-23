from services.timeline_service import TimelineService
import re
import time
from pathlib import Path
from uuid import uuid4

from loguru import logger

from services.tts_service import TTSService
from services.audio_service import AudioService
from services.privacy_service import PrivacyService
from backend.schemas import PodcastScript


class VoiceAgent:

    MAX_SEGMENT_RETRIES = 2
    MIN_SEGMENT_BYTES = 1024
    JOB_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")

    def __init__(self):

        self.tts = TTSService()
        self.audio_service = AudioService()

    def synthesize_segment(self, text, speaker, output_path, index):

        last_error = None

        for attempt in range(1, self.MAX_SEGMENT_RETRIES + 2):

            try:

                audio_path = self.tts.generate_audio(
                    text=text,
                    speaker=speaker,
                    output_path=output_path
                )

                produced = Path(audio_path)

                if (
                    not produced.is_file()
                    or produced.stat().st_size < self.MIN_SEGMENT_BYTES
                ):
                    raise RuntimeError(
                        "TTS produced an empty or missing file."
                    )

                return audio_path

            except Exception as error:

                last_error = error

                logger.warning(
                    "[Voice Agent] Segment {} attempt {} failed: {}: {}",
                    index,
                    attempt,
                    type(error).__name__,
                    error
                )

        raise RuntimeError(
            f"Segment {index} failed after "
            f"{self.MAX_SEGMENT_RETRIES + 1} attempts: {last_error}"
        )

    def close(self):
        self.tts.close()

    def run(
        self,
        script,
        output_dir=None,
        job_id=None,
        overwrite=False
    ):

        script = PodcastScript.model_validate(script)

        privacy = PrivacyService()

        fields = [script.title]

        fields.extend(
            line.text for line in script.dialogue
        )

        if any(
            privacy.contains_sensitive_data(text)
            for text in fields
        ):

            logger.warning(
                "[Voice Agent] Audio generation blocked "
                "by privacy validation"
            )

            raise ValueError(
                "Script contains sensitive information. "
                "Correction is required before audio generation."
            )

        logger.info(
            "[Voice Agent] Final privacy validation passed"
        )

        # Anchored to the project root so it matches the API's OUTPUT_DIR
        # whatever directory the server was launched from.
        output_dir = output_dir or (
            Path(__file__).resolve().parents[1] / "outputs"
        )

        job_id = job_id or str(uuid4())

        # job_id becomes a directory name: block path traversal.
        if not self.JOB_ID_PATTERN.fullmatch(job_id):
            raise ValueError("Invalid job_id.")

        job_dir = Path(output_dir) / job_id
        segments_dir = job_dir / "segments"
        final_mp3 = job_dir / "podcast.mp3"

        # Guards against duplicate execution overwriting a finished job.
        if final_mp3.exists() and not overwrite:
            raise FileExistsError(
                f"Audio for job {job_id} already exists."
            )

        segments_dir.mkdir(parents=True, exist_ok=True)

        audio_files = []
        total = len(script.dialogue)
        started = time.perf_counter()

        logger.info(
            "[Voice Agent] Job {}: generating {} segments",
            job_id,
            total
        )

        for index, line in enumerate(script.dialogue, start=1):

            logger.info("[Voice Agent] Segment {}/{}", index, total)

            audio_files.append(
                self.synthesize_segment(
                    text=line.text,
                    speaker=line.speaker,
                    output_path=(
                        segments_dir / f"{index:03d}_{line.speaker}.wav"
                    ),
                    index=index
                )
            )

        synthesis_seconds = round(time.perf_counter() - started, 2)


        timeline = TimelineService.build(
            script.dialogue,
            audio_files
        )

        logger.info(
            "[Voice Agent] Speaker timeline generated: {}s",
            timeline["duration"]
        )

        wav_path = self.audio_service.merge_audio(
            audio_files=audio_files,
            output_path=job_dir / "podcast.wav"
        )

        mp3_path = self.audio_service.convert_to_mp3(
            wav_path=wav_path,
            mp3_path=final_mp3
        )

        logger.info(
            "[Voice Agent] Job {} completed (synthesis {}s)",
            job_id,
            synthesis_seconds
        )

        return {
            "job_id": job_id,
            "title": script.title,
            "status": "COMPLETED",
            "total_segments": total,
            "synthesis_seconds": synthesis_seconds,
            "timeline": timeline,
            "wav_path": wav_path,
            "mp3_path": mp3_path
        }
