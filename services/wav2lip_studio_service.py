"""Build active-speaker Wav2Lip face tracks for the integrated podcast studio."""
import math
from pathlib import Path
import tempfile

from backend import config
from services.intelligent_video_renderer import IntelligentVideoRenderer
from services.studio_face_animation_service import StudioFaceAnimationService
from services.wav2lip_service import Wav2LipService


class Wav2LipStudioService:
    FPS = 15
    SAMPLE_RATE = 24000
    STUDIO_IMAGE = StudioFaceAnimationService.STUDIO_IMAGE
    FACE_BOXES = StudioFaceAnimationService.FACE_BOXES

    @classmethod
    def active_speaker_turns(cls, timeline):
        """Validate 24 kHz speaker timeline and group active turns per host."""
        rate = int(timeline.get("sample_rate", 0))
        total = int(timeline.get("total_samples", 0))
        if rate != cls.SAMPLE_RATE or total <= 0:
            raise ValueError("Wav2Lip requires a valid 24 kHz audio timeline.")

        cursor = 0
        turns = {"Alex": [], "Sarah": []}
        for index, segment in enumerate(timeline.get("segments") or []):
            speaker = segment.get("speaker")
            start = int(segment.get("start_sample", -1))
            end = int(segment.get("end_sample", -1))
            if speaker not in turns or not cursor <= start < end <= total:
                raise ValueError("Invalid speaker range in audio timeline.")
            cursor = end
            turns[speaker].append(
                {
                    "index": index,
                    "start_sample": start,
                    "end_sample": end,
                }
            )
        if not any(turns.values()):
            raise ValueError("No speaker turns are available for animation.")
        return turns, total

    @classmethod
    def _even_target_size(cls, box):
        x1, y1, x2, y2 = box
        width = max(2, round((x2 - x1) * config.VIDEO_WIDTH / 1280))
        height = max(2, round((y2 - y1) * config.VIDEO_HEIGHT / 720))
        if width % 2:
            width += 1
        if height % 2:
            height += 1
        return width, height

    @classmethod
    def generate(cls, audio_path, timeline, hosts, output_dir):
        if not config.ENABLE_WAV2LIP:
            raise RuntimeError("Wav2Lip is disabled; enable it explicitly per process.")

        turns, total_samples = cls.active_speaker_turns(timeline)
        expected_hosts = {host["name"] for host in hosts}
        active_speakers = {speaker for speaker, items in turns.items() if items}
        if not active_speakers.issubset(expected_hosts):
            raise ValueError("Host configuration and active-speaker timeline differ.")

        audio_path = Path(audio_path).resolve()
        if not audio_path.is_file():
            raise FileNotFoundError(audio_path)

        audio_duration = IntelligentVideoRenderer.probe_duration(audio_path)
        timeline_duration = total_samples / cls.SAMPLE_RATE
        if abs(audio_duration - timeline_duration) > 0.5:
            raise ValueError("Podcast audio and speaker timeline duration mismatch.")

        frame_count = max(
            math.ceil(audio_duration * cls.FPS),
            math.ceil(total_samples * cls.FPS / cls.SAMPLE_RATE),
        )

        output_dir = Path(output_dir).resolve()
        output_dir.mkdir(parents=True, exist_ok=True)
        studio = StudioFaceAnimationService.load_studio()

        with tempfile.TemporaryDirectory(prefix="wav2lip_studio_") as temp_name:
            work = Path(temp_name)
            speaker_specs = {}
            for speaker in ("Alex", "Sarah"):
                speaker_turns = turns[speaker]
                if not speaker_turns:
                    continue
                box = cls.FACE_BOXES.get(speaker)
                if box is None:
                    raise ValueError(
                        f"No integrated studio crop configured for {speaker}."
                    )
                crop_path = work / f"{speaker.lower()}_face.png"
                studio.crop(box).convert("RGB").save(crop_path)
                out_w, out_h = cls._even_target_size(box)
                track_path = output_dir / f"{speaker.lower()}_wav2lip_faces.mp4"
                speaker_specs[speaker] = {
                    "crop_path": str(crop_path),
                    "output_path": str(track_path),
                    "out_width": out_w,
                    "out_height": out_h,
                    "turns": speaker_turns,
                }

            summary = Wav2LipService.generate_studio_tracks(
                audio_path=audio_path,
                total_samples_24k=total_samples,
                frame_count=frame_count,
                speakers=speaker_specs,
                work_dir=work,
            )

        animations = {}
        for speaker, spec in speaker_specs.items():
            animations[speaker] = {
                "video_path": spec["output_path"],
                "box": cls.FACE_BOXES[speaker],
                "animated_turns": len(spec["turns"]),
                "animated_frames": summary.get(speaker, {}).get("animated_frames", 0),
            }

        return {
            "studio_image": str(cls.STUDIO_IMAGE),
            "hosts": animations,
            "animation_model": "Wav2Lip-SD-GAN",
            "active_speaker_only": True,
        }
