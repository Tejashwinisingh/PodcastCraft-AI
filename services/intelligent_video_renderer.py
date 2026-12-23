import math
import subprocess
import tempfile
import json
from PIL import Image

from pathlib import Path
from bisect import bisect_right

from loguru import logger
from backend import config

from services.studio_render_service import (
    StudioRenderService
)


from services.character_animation_service import frame_speech_levels

from services.viseme_service import VisemeTrack

class IntelligentVideoRenderer:

    WIDTH = config.VIDEO_WIDTH
    HEIGHT = config.VIDEO_HEIGHT
    FPS = config.VIDEO_FPS
    BATCH_SIZE = config.VIDEO_BATCH_SIZE

    def __init__(self):

        self.renderer = StudioRenderService()

    @staticmethod
    def probe_duration(path):

        result = subprocess.run(
            [
                "ffprobe",
                "-v", "error",
                "-show_entries", "format=duration",
                "-of", "json",
                str(path)
            ],
            capture_output=True,
            text=True,
            check=True
        )

        return float(
            json.loads(result.stdout)
            ["format"]["duration"]
        )

    def build_schedule(self, plan, timeline):

        sample_rate = timeline["sample_rate"]
        segments = timeline["segments"]
        scenes = plan["scenes"]

        if sample_rate <= 0:
            raise ValueError("Invalid sample rate")

        if not segments:
            raise ValueError("Empty timeline")

        if len(segments) != len(scenes):
            raise ValueError(
                "Scene and timeline count mismatch"
            )

        schedule = []

        for index, (scene, segment) in enumerate(
            zip(scenes, segments)
        ):

            if scene["segment_id"] != index:
                raise ValueError("Invalid scene order")

            if scene["speaker"] != segment["speaker"]:
                raise ValueError("Speaker mismatch")

            start = (
                segment["start_sample"]
                / sample_rate
            )

            end = (
                segment["end_sample"]
                / sample_rate
            )

            if start < 0 or end <= start:
                raise ValueError("Invalid segment timing")

            if schedule and start < schedule[-1]["end"]:
                raise ValueError("Overlapping segments")

            schedule.append({
                "start": start,
                "end": end,
                "scene": scene
            })

        return schedule

    @staticmethod
    def open_face_streams(animations):
        streams = {}
        if not animations:
            return streams

        for speaker, item in animations.get("hosts", {}).items():
            x1, y1, x2, y2 = item["box"]
            width = max(1, round((x2 - x1) * config.VIDEO_WIDTH / 1280))
            height = max(1, round((y2 - y1) * config.VIDEO_HEIGHT / 720))
            errors = tempfile.TemporaryFile()
            command = [
                "ffmpeg", "-hide_banner", "-loglevel", "error",
                "-threads", str(config.FFMPEG_THREADS),
                "-i", str(item["video_path"]),
                "-filter_threads", str(config.FFMPEG_THREADS),
                "-vf", f"fps={config.VIDEO_FPS},scale={width}:{height}",
                "-an", "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
            ]
            try:
                process = subprocess.Popen(
                    command, stdout=subprocess.PIPE, stderr=errors
                )
            except BaseException:
                errors.close()
                IntelligentVideoRenderer.close_face_streams(streams)
                raise
            streams[speaker] = {
                "process": process,
                "errors": errors,
                "box": item["box"],
                "size": (width, height),
            }
        return streams

    @staticmethod
    def read_face_frames(streams):
        frames = {}
        for speaker, item in streams.items():
            width, height = item["size"]
            count = width * height * 3
            raw = item["process"].stdout.read(count)
            if len(raw) != count:
                item["errors"].seek(0)
                detail = item["errors"].read().decode(
                    "utf-8", errors="replace"
                )[-2000:]
                raise RuntimeError(
                    f"Studio face frame stream ended for {speaker}. {detail}"
                )
            frames[speaker] = {
                "frame": Image.frombytes("RGB", (width, height), raw),
                "box": item["box"],
            }
        return frames

    @staticmethod
    def close_face_streams(streams):
        for item in streams.values():
            process = item["process"]
            if process.stdout and not process.stdout.closed:
                process.stdout.close()
            if process.poll() is None:
                try:
                    process.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
            item["errors"].close()

    def run(
        self,
        plan,
        environment,
        hosts,
        timeline,
        audio_path,
        output_path,
        progress_callback=None
    ):

        audio_path = Path(audio_path).resolve()
        output_path = Path(output_path).resolve()

        if not audio_path.is_file():
            raise FileNotFoundError(audio_path)

        if output_path == audio_path:
            raise ValueError("Invalid output path")

        output_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        schedule = self.build_schedule(
            plan, timeline
        )

        duration = self.probe_duration(
            audio_path
        )

        expected_duration = (
            timeline["total_samples"]
            / timeline["sample_rate"]
        )

        if abs(duration - expected_duration) > 0.5:
            raise ValueError(
                "Audio and timeline duration mismatch"
            )

        total_frames = math.ceil(
            duration * self.FPS
        )

        starts = [
            item["start"] for item in schedule
        ]

        temporary_output = output_path.with_name(
            output_path.stem + ".partial.mp4"
        )

        command = [
            "ffmpeg",
            "-y",
            "-loglevel", "error",
            "-threads", str(config.FFMPEG_THREADS),
            "-filter_threads", str(config.FFMPEG_THREADS),
            "-filter_complex_threads", str(config.FFMPEG_THREADS),

            "-f", "rawvideo",
            "-pix_fmt", "rgb24",
            "-s", f"{self.WIDTH}x{self.HEIGHT}",
            "-r", str(self.FPS),
            "-i", "pipe:0",

            "-i", str(audio_path),

            "-map", "0:v:0",
            "-map", "1:a:0",

            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-crf", "23",
                "-threads", str(config.FFMPEG_THREADS),

            "-pix_fmt", "yuv420p",

            "-c:a", "aac",
            "-b:a", "128k",

            "-movflags", "+faststart",
            "-shortest",

            str(temporary_output)
        ]

        logger.info(
            "[Video Renderer] Duration={:.2f}s Frames={}",
            duration,
            total_frames
        )

        studio_image = None
        studio_animations = None
        face_streams = {}
        studio_image = plan.get("studio_image")
        if plan.get("studio_animation"):
            studio_image = (
                plan["studio_animation"].get("studio_image") or studio_image
            )
            studio_animations = plan["studio_animation"]
            face_streams = self.open_face_streams(studio_animations)

        with tempfile.TemporaryFile() as errors:

            process = subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stderr=errors
            )

            try:

                last_progress = -1

                viseme_track = VisemeTrack(timeline)
                print(f"[Video Renderer] Timed mouth shapes: {viseme_track.count}")
                speech_levels = frame_speech_levels(audio_path, self.FPS)
                for batch_start in range(0, total_frames, self.BATCH_SIZE):
                    batch_end = min(total_frames, batch_start + self.BATCH_SIZE)
                    for frame_index in range(batch_start, batch_end):

                        studio_face_frames = self.read_face_frames(face_streams)

                        t = frame_index / self.FPS

                        index = max(
                            0,
                            bisect_right(starts, t) - 1
                        )

                        entry = schedule[index]

                        scene = dict(entry["scene"])

                        if not (
                            entry["start"] <= t < entry["end"]
                        ):
                            scene["speaker"] = None
                            scene["subtitle"] = ""

                        active_face_frames = studio_face_frames
                        if (
                            studio_animations is not None
                            and studio_animations.get("active_speaker_only")
                            and studio_face_frames
                        ):
                            active_speaker = scene.get("speaker")
                            if active_speaker in studio_face_frames:
                                active_face_frames = {
                                    active_speaker: studio_face_frames[active_speaker]
                                }
                            else:
                                active_face_frames = {}

                        local_time = max(
                            0, t - entry["start"]
                        )

                        audio_level = (
                            float(speech_levels[frame_index])
                            if frame_index < len(speech_levels) else 0.0
                        )
                        viseme_pose = viseme_track.at(
                            (frame_index + 0.5) / self.FPS, audio_level
                        )
                        image = self.renderer.render(
                            scene,
                            environment,
                            hosts,
                            t=local_time
                        , speech_level=audio_level,
                            viseme_pose=viseme_pose,
                            animation_time=frame_index / self.FPS,
                            studio_image=studio_image,
                            studio_face_frames=active_face_frames,
                        )

                        if image.size != (self.WIDTH, self.HEIGHT):
                            raise ValueError(
                                f"Renderer returned {image.size}; expected "
                                f"{self.WIDTH}x{self.HEIGHT} native frames"
                            )

                        process.stdin.write(
                            image.convert("RGB").tobytes()
                        )

                        progress = int(
                            (frame_index + 1)
                            / total_frames * 100
                        )

                        if progress != last_progress:

                            last_progress = progress

                            if progress % 10 == 0:
                                logger.info(
                                    "[Video Renderer] {}%",
                                    progress
                                )

                            if progress_callback:
                                progress_callback(progress)

                process.stdin.close()

                if process.wait(timeout=120) != 0:

                    errors.seek(0)

                    raise RuntimeError(
                        errors.read().decode(
                            errors="replace"
                        )
                    )

                actual_duration = self.probe_duration(
                    temporary_output
                )

                if abs(actual_duration - duration) > 0.5:
                    raise RuntimeError(
                        "Rendered video duration mismatch"
                    )

                temporary_output.replace(output_path)

                self.close_face_streams(face_streams)

            except BaseException:

                if process.poll() is None:
                    process.kill()

                process.wait()

                if process.stdin and not process.stdin.closed:
                    process.stdin.close()

                temporary_output.unlink(
                    missing_ok=True
                )

                self.close_face_streams(face_streams)

                raise

        return {
            "status": "COMPLETED",
            "video_path": str(output_path),
            "duration": actual_duration,
            "resolution": f"{self.WIDTH}x{self.HEIGHT}",
            "fps": self.FPS,
            "total_frames": total_frames,
            "file_size": output_path.stat().st_size
        }
