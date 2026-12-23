"""Short rendered videos for each host mode and studio type."""
import json
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

from agents.host_director_agent import HostDirectorAgent
from services.environment_service import EnvironmentService
from services.intelligent_video_renderer import IntelligentVideoRenderer
from services.presentation_planner import analyze, plan


OUTPUT = Path("outputs/studio_mode_tests")
RATE = 24000
SECONDS = 0.8


def probe(path):
    result = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_streams", "-show_format",
            "-of", "json", str(path),
        ],
        check=True, capture_output=True, text=True,
    )
    return json.loads(result.stdout)


def render_case(name, lines, mode, grade=None):
    script = {
        "title": name,
        "dialogue": [
            {"speaker": speaker, "text": text}
            for speaker, text in lines
        ],
    }
    analysis = analyze(script, mode, grade)
    environment = EnvironmentService.configure(analysis)
    hosts = HostDirectorAgent().run(script, environment)
    visual = plan(script, analysis)
    samples = int(RATE * SECONDS)
    pieces = []
    segments = []
    cursor = 0

    for index, (speaker, _text) in enumerate(lines):
        tone = np.zeros(samples, dtype=np.float32)
        if index == 0:
            tone[::40] = 0.2
        pieces.append(tone)
        start = cursor
        cursor += samples
        segment = {
            "speaker": speaker,
            "start_sample": start,
            "end_sample": cursor,
            "visemes": [
                [0, samples // 3, "MBP"],
                [samples // 3, 2 * samples // 3, "OPEN"],
                [2 * samples // 3, samples, "REST"],
            ],
        }
        segments.append(segment)
        if index < len(lines) - 1:
            pause = int(RATE * 0.2)
            pieces.append(np.zeros(pause, dtype=np.float32))
            cursor += pause

    OUTPUT.mkdir(parents=True, exist_ok=True)
    audio = OUTPUT / f"{name}.wav"
    sf.write(audio, np.concatenate(pieces), RATE)

    result = IntelligentVideoRenderer().run(
        plan=visual,
        environment=environment,
        hosts=hosts,
        timeline={
            "sample_rate": RATE,
            "total_samples": cursor,
            "segments": segments,
        },
        audio_path=audio,
        output_path=OUTPUT / f"{name}.mp4",
    )

    info = probe(result["video_path"])
    kinds = {stream["codec_type"] for stream in info["streams"]}
    duration = float(info["format"]["duration"])
    expected = cursor / RATE

    assert result["status"] == "COMPLETED"
    assert kinds == {"video", "audio"}
    assert abs(duration - expected) <= 0.5
    assert Path(result["video_path"]).stat().st_size > 1024

    return {
        "environment": analysis["environment"],
        "style": analysis["visual_style"],
        "voice_mode": hosts["voice_mode"],
        "hosts": [host["name"] for host in hosts["hosts"]],
        "visuals": [scene["visual_type"] for scene in visual["scenes"]],
        "duration": round(duration, 3),
        "file": result["video_path"],
    }


def main():
    female = render_case(
        "kids_female",
        [
            ("Sarah", "The Earth orbits the Sun."),
            ("Sarah", "Count the three red apples."),
        ],
        "classroom",
        "Class 2",
    )
    assert female["voice_mode"] == "female"
    assert female["hosts"] == ["Sarah"]
    assert female["environment"] == "kids_classroom"
    assert female["visuals"][0] == "solar_system"
    assert female["visuals"][1] == "counting"
    print("PASS", female)

    male = render_case(
        "academic_male",
        [
            ("Alex", "A plant cell has a cell wall."),
            ("Alex", "The diagram shows that cell wall."),
        ],
        "classroom",
        "Class 9",
    )
    assert male["voice_mode"] == "male"
    assert male["hosts"] == ["Alex"]
    assert male["environment"] == "academic_classroom"
    assert male["visuals"] == ["diagram", "diagram"]
    print("PASS", male)

    dual = render_case(
        "enterprise_dual",
        [
            ("Alex", "New employees complete registration, then start training."),
            ("Sarah", "The next step is the assessment."),
        ],
        "enterprise",
    )
    assert dual["voice_mode"] == "dual"
    assert dual["hosts"] == ["Alex", "Sarah"]
    assert dual["environment"] == "corporate_studio"
    assert dual["visuals"][0] == "flowchart"
    print("PASS", dual)

    professional = render_case(
        "professional_male",
        [
            ("Alex", "Machine learning helps analyze business data."),
            ("Alex", "Software teams use those patterns carefully."),
        ],
        "podcast",
    )
    assert professional["environment"] == "technology_studio"
    assert professional["hosts"] == ["Alex"]
    assert professional["visuals"][0] == "concept_cards"
    print("PASS", professional)
    print("ALL STUDIO MODE VIDEOS PASSED")


if __name__ == "__main__":
    main()
