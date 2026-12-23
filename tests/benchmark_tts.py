import time
import torch
import soundfile as sf

from pathlib import Path
from services.tts_service import TTSService

text = """
Python is a powerful programming language.
It is widely used in artificial intelligence,
automation, and software development.
Object-oriented programming helps developers
organize their code using classes and objects.
"""

start = time.perf_counter()

tts = TTSService()

load_time = time.perf_counter() - start

output_dir = Path("outputs/benchmarks")
output_dir.mkdir(parents=True, exist_ok=True)

print("\nDevice:", tts.device)
print("Model loading time:", round(load_time, 2))

for speaker in ["Alex", "Sarah"]:

    output = output_dir / f"{tts.device}_{speaker}.wav"

    start = time.perf_counter()

    tts.generate_audio(text, speaker, output)

    if tts.device == "cuda":
        torch.cuda.synchronize()

    elapsed = time.perf_counter() - start

    audio_duration = sf.info(str(output)).duration

    print("\nSpeaker:", speaker)
    print("Device:", tts.device)
    print("Generation time:", round(elapsed, 2))
    print("Audio duration:", round(audio_duration, 2))
    print("Real-time factor:", round(elapsed / audio_duration, 3))

    assert audio_duration > 0

if tts.device == "cuda":
    print(
        "\nPeak GPU memory:",
        round(torch.cuda.max_memory_allocated() / 1024**2, 2),
        "MB"
    )

print("\nPASS: TTS benchmark completed")
