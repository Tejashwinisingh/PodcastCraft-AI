import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf


class AudioService:

    def __init__(self):
        self.sample_rate = 24000

    def merge_audio(
        self,
        audio_files,
        output_path,
        pause_duration=0.4
    ):

        if not audio_files:
            raise ValueError("No audio files provided")

        segments = []

        silence = np.zeros(
            int(self.sample_rate * pause_duration),
            dtype=np.float32
        )

        for index, audio_file in enumerate(audio_files):

            audio, sample_rate = sf.read(
                audio_file,
                dtype="float32"
            )

            if sample_rate != self.sample_rate:
                raise ValueError("Sample rate mismatch")

            if audio.ndim != 1:
                raise ValueError("Expected mono audio")

            segments.append(audio)

            if index < len(audio_files) - 1:
                segments.append(silence)

        final_audio = np.concatenate(segments)

        output_path = Path(output_path)

        output_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        sf.write(
            str(output_path),
            final_audio,
            self.sample_rate
        )

        print("[Audio Service] Audio merged")

        return str(output_path)

    def convert_to_mp3(self, wav_path, mp3_path):

        command = [
            "ffmpeg",
            "-y",
            "-i", str(wav_path),
            "-codec:a", "libmp3lame",
            "-b:a", "128k",
            str(mp3_path)
        ]

        subprocess.run(
            command,
            check=True,
            capture_output=True,
            text=True
        )

        print("[Audio Service] MP3 generated")

        return str(mp3_path)