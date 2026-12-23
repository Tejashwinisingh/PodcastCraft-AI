import json

from pathlib import Path

from services.audio_duration_service import (
    AudioDurationService
)


def main():

    audio_files = list(
        Path("outputs").rglob("podcast.mp3")
    )

    if not audio_files:

        raise FileNotFoundError(
            "No generated podcast MP3 found."
        )

    latest_audio = max(
        audio_files,
        key=lambda path: path.stat().st_mtime
    )

    print("Testing audio:", latest_audio)

    service = AudioDurationService()

    actual_duration = service.get_duration(
        latest_audio
    )

    assert actual_duration > 0

    print(
        "[PASS] Audio duration measurement"
    )

    # Test target: one minute.

    report = service.validate_duration(
        audio_path=latest_audio,
        requested_duration=1
    )

    assert report["status"] in {
        "PASSED",
        "WARNING"
    }

    assert isinstance(
        report["within_range"],
        bool
    )

    output_path = Path(
        "outputs/audio_duration_report.json"
    )

    output_path.write_text(
        json.dumps(report, indent=4),
        encoding="utf-8"
    )

    print("[PASS] Duration report validation")

    print("Report saved:", output_path)

    print("Audio duration test completed.")


if __name__ == "__main__":

    main()