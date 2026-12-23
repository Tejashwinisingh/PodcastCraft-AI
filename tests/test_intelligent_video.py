import json
import time
from pathlib import Path

import soundfile as sf
import numpy as np

from services.tts_service import TTSService
from services.environment_service import EnvironmentService
from agents.host_director_agent import HostDirectorAgent
from services.intelligent_video_renderer import (
    IntelligentVideoRenderer
)

from services.viseme_service import attach_timing

output = Path("outputs/intelligent_video_test")
output.mkdir(parents=True, exist_ok=True)

script = {
    "title": "Our Solar System",
    "dialogue": [
        {
            "speaker": "Sarah",
            "text": "The Sun is a star at the center of our solar system."
        },
        {
            "speaker": "Sarah",
            "text": "The Earth revolves around the Sun."
        }
    ]
}

analysis = {
    "topic": "Solar System",
    "environment": "kids_classroom",
    "visual_style": "cartoon_3d",
    "projector_title": "Our Solar System",
    "key_concepts": ["Sun", "Earth"],
    "visual_objects": ["Sun", "Earth"]
}

environment = EnvironmentService.configure(
    analysis
)

hosts = HostDirectorAgent().run(
    script, environment
)

tts = TTSService()

audio_parts = []
segments = []
scenes = []

cursor = 0
sample_rate = 24000

for index, dialogue in enumerate(
    script["dialogue"]
):

    wav = output / f"segment_{index}.wav"

    tts.generate_audio(
        dialogue["text"],
        dialogue["speaker"],
        wav
    )

    samples, rate = sf.read(
        wav,
        dtype="float32"
    )

    assert rate == sample_rate
    assert samples.ndim == 1

    start = cursor
    end = start + len(samples)

    segments.append({
        "speaker": dialogue["speaker"],
        "start_sample": start,
        "end_sample": end
    })

    assert attach_timing(segments[-1], wav, sample_rate), "Missing phoneme timing"
    print(f"PASS: Segment {index+1}: {len(segments[-1]['visemes'])} timed mouth shapes")

    audio_parts.append(samples)

    cursor = end

    if index < len(script["dialogue"]) - 1:

        pause = np.zeros(
            int(sample_rate * 0.4),
            dtype=np.float32
        )

        audio_parts.append(pause)
        cursor += len(pause)

    scenes.append({
        "segment_id": index,
        "title": (
            "The Sun"
            if index == 0
            else "Earth's Revolution"
        ),
        "visual_type": "solar_system",
        "labels": ["Sun", "Earth"],
        "speaker": dialogue["speaker"],
        "subtitle": dialogue["text"]
    })

audio = output / "lesson.wav"

sf.write(
    audio,
    np.concatenate(audio_parts),
    sample_rate
)

timeline = {
    "sample_rate": sample_rate,
    "total_samples": cursor,
    "segments": segments
}

plan = {
    "scenes": scenes
}

renderer = IntelligentVideoRenderer()

start = time.perf_counter()

result = renderer.run(
    plan=plan,
    environment=environment,
    hosts=hosts,
    timeline=timeline,
    audio_path=audio,
    output_path=output / "solar_system.mp4"
)

elapsed = time.perf_counter() - start

print(json.dumps(result, indent=4))

print(
    "Rendering time:",
    round(elapsed, 2),
    "seconds"
)

assert result["status"] == "COMPLETED"
assert Path(result["video_path"]).is_file()
assert result["file_size"] > 1024

print("\nPASS: Intelligent Video Rendering")
