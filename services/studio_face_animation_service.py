"""Create sparse MuseTalk face tracks for only the active dialogue turns."""
import math
from pathlib import Path
import subprocess
import tempfile

import cv2
import numpy as np
from PIL import Image, ImageOps
import soundfile as sf

from backend import config
from services.lip_sync_service import LipSyncService


class StudioFaceAnimationService:
    WIDTH = 1280
    HEIGHT = 720
    FPS = 15
    SAMPLE_RATE = 24000
    CONTEXT_SAMPLES = 6000
    MIN_CLIP_SAMPLES = 24000
    STUDIO_IMAGE = (
        Path(__file__).resolve().parents[1]
        / "assets/studio/podcast_studio.webp"
    )
    FACE_BOXES = {
        "Alex": (235, 35, 555, 355),
        "Sarah": (780, 20, 1100, 340),
    }

    @classmethod
    def load_studio(cls):
        if not cls.STUDIO_IMAGE.is_file():
            raise FileNotFoundError("Shared podcast studio image is missing")
        with Image.open(cls.STUDIO_IMAGE) as image:
            return ImageOps.fit(
                image.convert("RGB"), (cls.WIDTH, cls.HEIGHT),
                method=Image.Resampling.LANCZOS,
            )

    @classmethod
    def speech_frame_ranges(cls, timeline):
        """Validate the audio timeline and map each speaker turn to CFR frames."""
        rate = int(timeline.get("sample_rate", 0))
        total = int(timeline.get("total_samples", 0))
        if rate != cls.SAMPLE_RATE or total <= 0:
            raise ValueError("MuseTalk requires a valid 24 kHz audio timeline.")
        cursor = 0
        ranges = {"Alex": [], "Sarah": []}
        for index, segment in enumerate(timeline.get("segments") or []):
            speaker = segment.get("speaker")
            start = int(segment.get("start_sample", -1))
            end = int(segment.get("end_sample", -1))
            if speaker not in ranges or not cursor <= start < end <= total:
                raise ValueError("Invalid speaker range in audio timeline.")
            cursor = end
            start_frame = round(start * cls.FPS / rate)
            end_frame = round(end * cls.FPS / rate)
            if end_frame <= start_frame:
                end_frame = start_frame + 1
            ranges[speaker].append({
                "index": index,
                "start_sample": start,
                "end_sample": end,
                "start_frame": start_frame,
                "end_frame": end_frame,
            })
        if not any(ranges.values()):
            raise ValueError("No speaker turns are available for animation.")
        return ranges, math.ceil(total * cls.FPS / rate)

    @classmethod
    def _decode_audio(cls, audio_path, wav_path, expected_samples):
        ffmpeg = LipSyncService.check_assets()
        subprocess.run(
            [
                str(ffmpeg), "-nostdin", "-hide_banner", "-loglevel", "error",
                "-threads", "2", "-i", str(audio_path), "-vn", "-ac", "1",
                "-ar", str(cls.SAMPLE_RATE), "-c:a", "pcm_s16le", str(wav_path),
            ], check=True, capture_output=True, timeout=120,
        )
        audio, sample_rate = sf.read(wav_path, dtype="float32")
        if sample_rate != cls.SAMPLE_RATE or audio.ndim != 1:
            raise ValueError("Could not decode podcast audio as mono 24 kHz PCM.")
        if abs(len(audio) - expected_samples) > 960:
            raise ValueError("Podcast audio and speaker timeline do not align.")
        if len(audio) < expected_samples:
            audio = np.pad(audio, (0, expected_samples - len(audio)))
        return audio[:expected_samples]

    @classmethod
    def _make_active_clips(cls, audio, timeline, ranges, work_dir):
        clips = {"Alex": {}, "Sarah": {}}
        specs = {"Alex": [], "Sarah": []}
        total = len(audio)
        for speaker, speaker_ranges in ranges.items():
            for turn in speaker_ranges:
                start, end = turn["start_sample"], turn["end_sample"]
                left = max(0, start - cls.CONTEXT_SAMPLES)
                right = min(total, end + cls.CONTEXT_SAMPLES)
                clip = audio[left:right]
                pad_left = max(0, cls.CONTEXT_SAMPLES - start)
                pad_right = max(0, end + cls.CONTEXT_SAMPLES - total)
                clip_origin = left - pad_left
                if len(clip) + pad_left + pad_right < cls.MIN_CLIP_SAMPLES:
                    extra = cls.MIN_CLIP_SAMPLES - (len(clip) + pad_left + pad_right)
                    before = extra // 2
                    pad_left += before
                    pad_right += extra - before
                    clip_origin -= before
                if pad_left or pad_right:
                    clip = np.pad(clip, (pad_left, pad_right))
                key = f"turn_{turn['index']:04d}"
                path = Path(work_dir) / f"{speaker.lower()}_{key}.wav"
                sf.write(path, clip, cls.SAMPLE_RATE, subtype="PCM_16")
                clips[speaker][key] = path
                specs[speaker].append({
                    **turn,
                    "key": key,
                    "clip_origin_sample": clip_origin,
                    "source_frame_offset": round(
                        (start - clip_origin) * cls.FPS / cls.SAMPLE_RATE
                    ),
                })
        return clips, specs

    @classmethod
    def _make_still_video(cls, image_path, output_path, ffmpeg):
        subprocess.run(
            [
                str(ffmpeg), "-nostdin", "-hide_banner", "-loglevel", "error",
                "-y", "-threads", "2", "-loop", "1", "-framerate",
                str(cls.FPS), "-i", str(image_path), "-frames:v", "1",
                "-c:v", "ffv1", str(output_path),
            ], check=True, capture_output=True, timeout=20,
        )

    @staticmethod
    def _generated_for_speaker(speaker, specs, generated):
        clips = {
            key: path for (host, key), path in generated.items()
            if host == speaker
        }
        if len(specs) != len(clips):
            raise RuntimeError(f"MuseTalk did not return every {speaker} turn.")
        return clips

    @classmethod
    def _assemble_host_track(
        cls, speaker, base_crop, specs, generated, frame_count, output_path, ffmpeg
    ):
        """Stream a static listener plate plus only that host's generated turns."""
        host_generated = cls._generated_for_speaker(speaker, specs, generated)
        schedule = [
            {**spec, "video": host_generated[spec["key"]]}
            for spec in specs
        ]
        schedule.sort(key=lambda item: item["start_frame"])
        for previous, current in zip(schedule, schedule[1:]):
            if previous["end_frame"] > current["start_frame"]:
                raise ValueError("Overlapping speaker turns cannot be composited safely.")

        height, width = base_crop.shape[:2]
        command = [
            str(ffmpeg), "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
            "-threads", "2", "-filter_threads", "2",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-video_size",
            f"{width}x{height}", "-framerate", str(cls.FPS), "-i", "pipe:0",
            "-an", "-frames:v", str(frame_count), "-c:v", "libx264",
            "-preset", "ultrafast", "-crf", "22", "-threads", "2",
            "-pix_fmt", "yuv420p", str(output_path),
        ]
        with tempfile.TemporaryFile() as errors:
            process = subprocess.Popen(
                command, stdin=subprocess.PIPE, stderr=errors
            )
            active_index = 0
            active_capture = None
            try:
                cv2.setNumThreads(1)
                for frame_index in range(frame_count):
                    while (
                        active_index < len(schedule)
                        and frame_index >= schedule[active_index]["end_frame"]
                    ):
                        if active_capture is not None:
                            active_capture.release()
                            active_capture = None
                        active_index += 1

                    frame = base_crop
                    if active_index < len(schedule):
                        turn = schedule[active_index]
                        if turn["start_frame"] <= frame_index < turn["end_frame"]:
                            if active_capture is None:
                                active_capture = cv2.VideoCapture(str(turn["video"]))
                                if not active_capture.isOpened():
                                    raise RuntimeError(
                                        f"Cannot read MuseTalk clip for {speaker}."
                                    )
                                active_capture.set(
                                    cv2.CAP_PROP_POS_FRAMES,
                                    turn["source_frame_offset"],
                                )
                            ok, bgr = active_capture.read()
                            if not ok:
                                raise RuntimeError(
                                    f"MuseTalk clip ended before {speaker}'s turn "
                                    f"at output frame {frame_index}."
                                )
                            frame = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
                            if frame.shape[:2] != (height, width):
                                frame = cv2.resize(
                                    frame, (width, height),
                                    interpolation=cv2.INTER_AREA,
                                )
                    try:
                        process.stdin.write(np.ascontiguousarray(frame).tobytes())
                    except BrokenPipeError:
                        errors.seek(0)
                        raise RuntimeError(
                            "FFmpeg stopped while assembling the face timeline: "
                            + errors.read().decode(errors="replace")[-1500:]
                        ) from None
                process.stdin.close()
                if process.wait(timeout=120) != 0:
                    errors.seek(0)
                    raise RuntimeError(
                        "FFmpeg could not assemble the face timeline: "
                        + errors.read().decode(errors="replace")[-1500:]
                    )
            except BaseException:
                if active_capture is not None:
                    active_capture.release()
                if process.poll() is None:
                    process.kill()
                process.wait()
                output_path.unlink(missing_ok=True)
                raise
            finally:
                if active_capture is not None:
                    active_capture.release()

    @classmethod
    def generate(cls, audio_path, timeline, hosts, output_dir):
        if not config.ENABLE_MUSETALK:
            raise RuntimeError("MuseTalk is disabled; enable it explicitly per process.")
        ranges, frame_count = cls.speech_frame_ranges(timeline)
        output_dir = Path(output_dir).resolve()
        output_dir.mkdir(parents=True, exist_ok=True)
        ffmpeg = LipSyncService.check_assets()
        studio = cls.load_studio()
        expected_hosts = {host["name"] for host in hosts}
        if expected_hosts != {speaker for speaker, turns in ranges.items() if turns}:
            raise ValueError("Host configuration and active-speaker timeline differ.")

        with tempfile.TemporaryDirectory(prefix="studio_face_turns_") as name:
            work = Path(name)
            decoded = work / "podcast.wav"
            audio = cls._decode_audio(
                audio_path, decoded, int(timeline["total_samples"])
            )
            active_clips, specs = cls._make_active_clips(
                audio, timeline, ranges, work
            )
            inputs = {}
            crops = {}
            for speaker, turn_specs in specs.items():
                if not turn_specs:
                    continue
                box = cls.FACE_BOXES.get(speaker)
                if box is None:
                    raise ValueError(f"No integrated studio crop configured for {speaker}.")
                crop_path = work / f"{speaker.lower()}_face.png"
                crop = studio.crop(box).convert("RGB")
                crop.save(crop_path)
                still_video = work / f"{speaker.lower()}_face.mkv"
                cls._make_still_video(crop_path, still_video, ffmpeg)
                crops[speaker] = np.asarray(crop)
                inputs[speaker] = {
                    "video_path": still_video,
                    "clips": active_clips[speaker],
                }

            generated = LipSyncService.generate_studio_segments(inputs, work)
            animations = {}
            for speaker, turn_specs in specs.items():
                if not turn_specs:
                    continue
                box = cls.FACE_BOXES[speaker]
                track = output_dir / f"{speaker.lower()}_sparse_faces.mp4"
                cls._assemble_host_track(
                    speaker, crops[speaker], turn_specs, generated,
                    frame_count, track, ffmpeg,
                )
                animations[speaker] = {
                    "video_path": str(track),
                    "source_crop": str(inputs[speaker]["video_path"]),
                    "box": box,
                    "animated_turns": len(turn_specs),
                }

        return {
            "studio_image": str(cls.STUDIO_IMAGE),
            "hosts": animations,
            "animation_model": "MuseTalk 1.5",
            "active_turns_only": True,
        }
