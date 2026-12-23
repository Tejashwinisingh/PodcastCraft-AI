import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf


class MotionService:

    @staticmethod
    def create_speaker_tracks(audio_path, timeline, output_dir):

        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        sample_rate = timeline["sample_rate"]
        total_samples = timeline["total_samples"]

        decoded = output_dir / "decoded.wav"

        subprocess.run([
            "ffmpeg", "-y",
            "-i", str(audio_path),
            "-ac", "1",
            "-ar", str(sample_rate),
            str(decoded)
        ], check=True, capture_output=True)

        audio, rate = sf.read(decoded, dtype="float32")

        if rate != sample_rate:
            raise ValueError("Sample rate mismatch")

        if abs(len(audio) - total_samples) > 960:
            raise ValueError("Audio timeline mismatch")

        audio = np.pad(
            audio,
            (0, max(0, total_samples - len(audio)))
        )[:total_samples]

        tracks = {
            "Alex": np.zeros(total_samples, dtype=np.float32),
            "Sarah": np.zeros(total_samples, dtype=np.float32)
        }

        previous_end = 0

        for segment in timeline["segments"]:

            speaker = segment["speaker"]
            start = segment["start_sample"]
            end = segment["end_sample"]

            if not previous_end <= start < end <= total_samples:
                raise ValueError("Invalid speaker timestamps")

            tracks[speaker][start:end] = audio[start:end]
            previous_end = end

        result = {}

        for speaker, track in tracks.items():

            path = output_dir / f"{speaker.lower()}_track.wav"

            sf.write(path, track, sample_rate)

            result[speaker] = str(path)

        decoded.unlink(missing_ok=True)

        return result
