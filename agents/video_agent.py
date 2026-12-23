
import json
import math
import re
import subprocess
import time
from pathlib import Path
from uuid import uuid4

from loguru import logger


class VideoAgent:
    """Generate a static studio video from verified podcast audio."""

    ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
    DURATION_TOLERANCE_SECONDS = 1.0

    def __init__(self):

        self.base_dir = Path(__file__).resolve().parents[1]

        self.output_dir = self.base_dir / "outputs" / "videos"

        self.output_dir.mkdir(
            parents=True,
            exist_ok=True
        )

        self.width = 1280
        self.height = 720
        self.fps = 25

    def validate_file(self, file_path):

        path = Path(file_path).resolve()

        if not path.is_file():
            raise FileNotFoundError(
                f"File not found: {path.name}"
            )

        return path

    def run_command(self, command):

        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=1800
        )

        if result.returncode != 0:
            raise RuntimeError(result.stderr[-3000:])

        return result.stdout

    def get_media_info(self, file_path):

        output = self.run_command([
            "ffprobe",
            "-v", "error",
            "-show_format",
            "-show_streams",
            "-of", "json",
            str(file_path)
        ])

        return json.loads(output)

    def get_duration(self, file_path):

        info = self.get_media_info(file_path)

        duration = float(info["format"]["duration"])

        if not math.isfinite(duration) or duration <= 0:
            raise ValueError("Invalid media duration")

        return duration

    def create_video(
        self,
        image_path,
        audio_path,
        output_path
    ):

        audio_duration = self.get_duration(audio_path)

        video_filter = (
            f"scale={self.width}:{self.height}:"
            "force_original_aspect_ratio=decrease,"
            f"pad={self.width}:{self.height}:"
            "(ow-iw)/2:(oh-ih)/2,"
            "setsar=1"
        )

        self.run_command([
            "ffmpeg",
            "-y",

            "-loop", "1",
            "-framerate", str(self.fps),
            "-i", str(image_path),

            "-i", str(audio_path),

            "-map", "0:v:0",
            "-map", "1:a:0",

            "-vf", video_filter,

            "-c:v", "libx264",
            "-preset", "fast",
            "-tune", "stillimage",
            "-crf", "23",

            "-pix_fmt", "yuv420p",

            "-c:a", "aac",
            "-b:a", "192k",

            # Explicit duration synchronization
            "-t", f"{audio_duration:.6f}",

            "-movflags", "+faststart",

            str(output_path)
        ])

        return output_path

    def validate_video(
        self,
        video_path,
        expected_duration
    ):

        info = self.get_media_info(video_path)

        streams = info.get("streams", [])

        has_video = any(
            s.get("codec_type") == "video"
            for s in streams
        )

        has_audio = any(
            s.get("codec_type") == "audio"
            for s in streams
        )

        actual_duration = float(
            info["format"]["duration"]
        )

        difference = abs(
            expected_duration - actual_duration
        )

        approved = (
            has_video
            and has_audio
            and math.isfinite(actual_duration)
            and actual_duration > 0
            and difference <= self.DURATION_TOLERANCE_SECONDS
        )

        return {
            "approved": approved,
            "has_video": has_video,
            "has_audio": has_audio,
            "expected_duration": round(
                expected_duration, 2
            ),
            "actual_duration": round(
                actual_duration, 2
            ),
            "duration_difference": round(
                difference, 2
            )
        }

    def run(
        self,
        audio_path,
        image_path,
        video_id=None
    ):

        start_time = time.perf_counter()

        stage = "INITIALIZATION"

        job_dir = None
        output_path = None
        temporary_path = None
        directory_created = False

        video_id = video_id or str(uuid4())

        try:

            if (
                not isinstance(video_id, str)
                or not self.ID_PATTERN.fullmatch(video_id)
            ):
                raise ValueError("Invalid video_id")

            stage = "INPUT_VALIDATION"

            audio_path = self.validate_file(audio_path)

            image_path = self.validate_file(image_path)

            audio_duration = self.get_duration(audio_path)

            stage = "OUTPUT_INITIALIZATION"

            job_dir = self.output_dir / video_id

            # Prevent duplicate generation and overwriting.
            job_dir.mkdir(
                parents=True,
                exist_ok=False
            )

            directory_created = True

            output_path = job_dir / "podcast.mp4"

            temporary_path = job_dir / "podcast_temp.mp4"

            logger.info(
                "[Video Agent] {}: audio {:.2f}s, generating video",
                video_id,
                audio_duration
            )

            stage = "VIDEO_GENERATION"

            self.create_video(
                image_path,
                audio_path,
                temporary_path
            )

            stage = "VIDEO_VALIDATION"

            validation = self.validate_video(
                temporary_path,
                audio_duration
            )

            if not validation["approved"]:

                raise RuntimeError(
                    f"Video validation failed: {validation}"
                )

            stage = "FINALIZATION"

            # Publish only after successful validation.
            temporary_path.replace(output_path)

            execution_time = round(
                time.perf_counter() - start_time,
                2
            )

            logger.info(
                "[Video Agent] {} completed in {}s",
                video_id,
                execution_time
            )

            return {
                "agent": "Video Agent",
                "video_id": video_id,
                "status": "COMPLETED",
                "generation_mode": "static_studio",
                "video_path": str(output_path),
                "resolution": f"{self.width}x{self.height}",
                "fps": self.fps,
                "duration": validation["actual_duration"],
                "file_size_mb": round(
                    output_path.stat().st_size
                    / (1024 * 1024),
                    2
                ),
                "validation": validation,
                "execution_time": execution_time
            }

        except Exception as error:

            logger.error(
                "[Video Agent] {} failed at {}: {}",
                video_id,
                stage,
                error
            )

            # Clean up only files created by this execution.
            if directory_created:

                if temporary_path is not None:
                    temporary_path.unlink(missing_ok=True)

                if output_path is not None:
                    output_path.unlink(missing_ok=True)

                if job_dir is not None:
                    try:
                        job_dir.rmdir()
                    except OSError:
                        pass

            return {
                "agent": "Video Agent",
                "video_id": video_id,
                "status": "FAILED",
                "failed_stage": stage,
                "error": str(error),
                "execution_time": round(
                    time.perf_counter() - start_time,
                    2
                )
            }
