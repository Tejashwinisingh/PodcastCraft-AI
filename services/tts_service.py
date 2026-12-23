from pathlib import Path
import gc

import time
import torch
import numpy as np
import soundfile as sf

from kokoro import KPipeline


from services.viseme_service import chunk_visemes, write_sidecar

class TTSService:

    def __init__(self):

        self.device = (
            "cuda" if torch.cuda.is_available()
            else "cpu"
        )

        print(f"[TTS] Using device: {self.device}")

        if self.device == "cuda":
            print(
                "[TTS] GPU:",
                torch.cuda.get_device_name(0)
            )

        self.pipeline = None
        self._load_pipeline()

        self.sample_rate = 24000

        self.voices = {
            "Alex": "am_michael",
            "Sarah": "af_heart"
        }

    def _load_pipeline(self):
        if self.pipeline is not None:
            return
        print("[TTS] Loading Kokoro model...")
        self.pipeline = KPipeline(
            lang_code="a",
            repo_id="hexgrad/Kokoro-82M",
            device=self.device
        )
        print("[TTS] Model loaded successfully")

    def close(self):
        """Release Kokoro weights and this process's unused CUDA cache."""
        pipeline, self.pipeline = self.pipeline, None
        del pipeline
        gc.collect()
        if self.device == "cuda":
            torch.cuda.empty_cache()

    def generate_audio(
        self,
        text,
        speaker,
        output_path
    ):

        if speaker not in self.voices:
            raise ValueError(
                f"Unsupported speaker: {speaker}"
            )

        if not text.strip():
            raise ValueError("Text cannot be empty")

        start_time = time.perf_counter()

        self._load_pipeline()

        voice = self.voices[speaker]

        print(f"[TTS] Generating voice for {speaker}")

        audio_segments = []
        viseme_rows = []
        viseme_offset = 0
        viseme_valid = True

        with torch.inference_mode():

            generator = self.pipeline(
                text,
                voice=voice,
                speed=1.0
            )

            for result in generator:

                audio = result.audio.detach().cpu().numpy()
                audio_segments.append(audio)
                rows = chunk_visemes(
                    result, viseme_offset, len(audio), self.sample_rate
                )
                if rows is None:
                    viseme_valid = False
                else:
                    viseme_rows.extend(rows)
                viseme_offset += len(audio)

        if not audio_segments:
            raise ValueError("No audio generated")

        final_audio = np.concatenate(
            audio_segments
        )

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

        try:
            write_sidecar(
                output_path, viseme_rows if viseme_valid else None,
                len(final_audio), self.sample_rate
            )
            if viseme_valid and viseme_rows:
                print(f"[TTS] Saved {len(viseme_rows)} timed mouth shapes")
            else:
                print("[TTS] No compatible phoneme timing; audio saved normally")
        except OSError:
            print("[TTS] Could not save optional mouth timing; audio saved normally")

        elapsed = time.perf_counter() - start_time

        audio_duration = (
            len(final_audio) / self.sample_rate
        )

        print(f"[TTS] Audio saved: {output_path}")
        print(f"[TTS] Processing time: {elapsed:.2f}s")
        print(f"[TTS] Audio duration: {audio_duration:.2f}s")

        return str(output_path)
