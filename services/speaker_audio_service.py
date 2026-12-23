
import json
from pathlib import Path

import numpy as np
import soundfile as sf
from loguru import logger


class SpeakerAudioService:

    SPEAKERS = ("Alex", "Sarah")

    def run(self, timeline_path):

        timeline_path = Path(timeline_path).resolve()

        data = json.loads(
            timeline_path.read_text(encoding="utf-8")
        )

        if not data.get("timeline_validated"):
            raise ValueError("Timeline is not validated")

        sample_rate = data["sample_rate"]
        total_samples = data["total_samples"]

        tracks = {
            speaker: np.zeros(
                total_samples,
                dtype=np.float32
            )
            for speaker in self.SPEAKERS
        }

        cursor = 0

        for event in data["timeline"]:

            start = event["start_sample"]
            end = event["end_sample"]

            if not (
                start == cursor
                and start < end <= total_samples
            ):
                raise ValueError("Invalid timeline boundaries")

            cursor = end

            if event["type"] == "pause":
                continue

            if event["type"] != "dialogue":
                raise ValueError("Unknown timeline event")

            speaker = event["speaker"]

            if speaker not in self.SPEAKERS:
                raise ValueError("Invalid speaker")

            audio, rate = sf.read(
                event["audio_path"],
                dtype="float32"
            )

            if rate != sample_rate:
                raise ValueError("Sample rate mismatch")

            if audio.ndim != 1:
                raise ValueError("Expected mono audio")

            if len(audio) != end - start:
                raise ValueError("Segment duration mismatch")

            tracks[speaker][start:end] = audio

        if cursor != total_samples:
            raise ValueError("Incomplete timeline")

        # Verify that both tracks reconstruct the original audio.
        original_audio, original_rate = sf.read(
            timeline_path.parent / "podcast.wav",
            dtype="float32"
        )

        reconstructed = (
            tracks["Alex"] + tracks["Sarah"]
        )

        if (
            original_rate != sample_rate
            or original_audio.shape != reconstructed.shape
            or not np.allclose(
                original_audio,
                reconstructed,
                atol=1 / 32768,
                rtol=0
            )
        ):
            raise RuntimeError(
                "Speaker tracks do not match original audio"
            )

        output_dir = (
            timeline_path.parent / "speaker_tracks"
        )

        output_dir.mkdir(
            parents=True,
            exist_ok=True
        )

        result = {
            "status": "COMPLETED",
            "sample_rate": sample_rate,
            "total_samples": total_samples,
            "duration": total_samples / sample_rate,
            "reconstruction_validated": True,
            "tracks": {}
        }

        for speaker, audio in tracks.items():

            output_path = (
                output_dir / f"{speaker.lower()}.wav"
            )

            sf.write(
                str(output_path),
                audio,
                sample_rate
            )

            result["tracks"][speaker] = {
                "audio_path": str(output_path),
                "duration": len(audio) / sample_rate
            }

            logger.info(
                "[Speaker Audio] {} track generated",
                speaker
            )

        return result
