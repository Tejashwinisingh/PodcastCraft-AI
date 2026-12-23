import subprocess
from pathlib import Path

from services.motion_service import MotionService
from services.lip_sync_service import LipSyncService


class MotionController:

    ROOT = Path(__file__).resolve().parents[1]

    @staticmethod
    def ffmpeg(*args):

        subprocess.run([
            "ffmpeg",
            "-hide_banner",
            "-loglevel", "error",
            "-y",
            *map(str, args)
        ], check=True)

    @classmethod
    def generate_preview(
        cls, audio_path, timeline, output_dir
    ):

        output_dir = Path(output_dir).resolve()
        output_dir.mkdir(parents=True, exist_ok=True)

        reference = (
            cls.ROOT /
            "assets/motions/shared_studio/reference.mp4"
        )

        segments = timeline["segments"]

        if not segments:
            raise ValueError("Speaker timeline is empty")

        duration = min(
            8.0,
            timeline["total_samples"] /
            timeline["sample_rate"]
        )

        start = 0.0

        for first, second in zip(
            segments, segments[1:]
        ):
            if first["speaker"] != second["speaker"]:
                boundary = (
                    first["end_sample"] /
                    timeline["sample_rate"]
                )
                start = max(0, boundary - 4)
                break

        total_duration = (
            timeline["total_samples"] /
            timeline["sample_rate"]
        )

        start = min(
            start,
            max(0, total_duration - duration)
        )

        tracks = MotionService.create_speaker_tracks(
            audio_path, timeline, output_dir
        )

        preview_audio = output_dir / "podcast.wav"

        cls.ffmpeg(
            "-ss", start,
            "-i", audio_path,
            "-t", duration,
            "-ac", 1,
            "-ar", 24000,
            preview_audio
        )

        studio = output_dir / "studio.mp4"

        cls.ffmpeg(
            "-i", reference,
            "-t", duration,
            "-vf", "scale=1920:1080,fps=25",
            "-an",
            "-c:v", "libx264",
            "-pix_fmt", "yuv420p",
            studio
        )

        animated = {}

        for speaker, crop in [
            ("Alex", "640:640:230:270"),
            ("Sarah", "640:640:1150:270")
        ]:

            host = output_dir / f"{speaker}.mp4"
            voice = output_dir / f"{speaker}_preview.wav"

            cls.ffmpeg(
                "-i", studio,
                "-vf", f"crop={crop}",
                "-an",
                "-c:v", "libx264",
                host
            )

            cls.ffmpeg(
                "-ss", start,
                "-i", tracks[speaker],
                "-t", duration,
                voice
            )

            animated[speaker] = LipSyncService.generate(
                speaker, host, voice
            )

        final = output_dir / "animated_podcast.mp4"

        cls.ffmpeg(
            "-i", studio,
            "-i", animated["Alex"],
            "-i", animated["Sarah"],
            "-i", preview_audio,
            "-filter_complex",
            "[0:v][1:v]overlay=230:270:shortest=1[v1];"
            "[v1][2:v]overlay=1150:270:shortest=1[vout]",
            "-map", "[vout]",
            "-map", "3:a:0",
            "-c:v", "libx264",
            "-preset", "fast",
            "-crf", 18,
            "-c:a", "aac",
            "-b:a", "192k",
            "-pix_fmt", "yuv420p",
            "-shortest",
            final
        )

        return {
            "status": "COMPLETED",
            "generation_mode": "animated_preview",
            "video_path": str(final),
            "preview_start": start,
            "duration": duration
        }
