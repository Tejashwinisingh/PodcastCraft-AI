from pathlib import Path
from uuid import uuid4
import json

from agents.voice_agent import VoiceAgent
from services.voice_config_service import VoiceConfigService

output_dir = Path("outputs/voice_mode_tests")

agent = VoiceAgent()

for mode in ["male", "female", "dual"]:

    print(f"\nTesting voice mode: {mode}")

    speakers = VoiceConfigService.get_speakers(mode)

    script = {
        "title": f"Python Fundamentals - {mode}",
        "dialogue": [
            {
                "speaker": speakers[0],
                "text": (
                    "Welcome to PodcastCraft AI. "
                    "Today we are learning about Python."
                )
            },
            {
                "speaker": speakers[-1],
                "text": (
                    "Python is a programming language "
                    "that supports object-oriented programming."
                )
            }
        ]
    }

    VoiceConfigService.validate_speakers(
        script["dialogue"],
        mode
    )

    result = agent.run(
        script=script,
        output_dir=output_dir,
        job_id=f"{mode}_{uuid4().hex[:8]}"
    )

    mp3 = Path(result["mp3_path"])

    assert result["status"] == "COMPLETED"
    assert mp3.is_file()
    assert mp3.stat().st_size > 1024

    VoiceConfigService.validate_speakers(
        result["timeline"]["segments"],
        mode
    )

    print(f"PASS: {mode} audio generated")
    print(f"MP3: {mp3}")
    print(f"Size: {mp3.stat().st_size} bytes")
    print(f"Duration: {result['timeline']['duration']:.2f}s")

    print(json.dumps(
        result["timeline"],
        indent=2
    ))

print("\nAll three voice audio tests passed.")
