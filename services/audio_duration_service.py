import json
import math
import subprocess

from pathlib import Path


class AudioDurationService:

    TOLERANCE = 0.10

    def get_duration(self, audio_path):

        path = Path(audio_path).resolve()

        if not path.is_file():

            raise FileNotFoundError(
                f"Audio file not found: {path}"
            )

        command = [
            "ffprobe",
            "-v", "error",
            "-show_entries", "format=duration",
            "-of", "json",
            str(path)
        ]

        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=True,
            timeout=30
        )

        data = json.loads(result.stdout)

        duration_seconds = float(
            data["format"]["duration"]
        )

        if (
            not math.isfinite(duration_seconds)
            or duration_seconds <= 0
        ):

            raise ValueError(
                "Invalid audio duration."
            )

        return duration_seconds

    def validate_duration(
        self,
        audio_path,
        requested_duration
    ):

        if (
            type(requested_duration) is not int
            or requested_duration < 1
        ):

            raise ValueError(
                "Duration must be a positive integer."
            )

        target_seconds = requested_duration * 60

        actual_seconds = self.get_duration(
            audio_path
        )

        minimum_seconds = (
            target_seconds * (1 - self.TOLERANCE)
        )

        maximum_seconds = (
            target_seconds * (1 + self.TOLERANCE)
        )

        difference = (
            actual_seconds - target_seconds
        )

        within_range = (
            minimum_seconds
            <= actual_seconds
            <= maximum_seconds
        )

        report = {
            "requested_duration_minutes": (
                requested_duration
            ),
            "target_seconds": target_seconds,
            "actual_seconds": round(
                actual_seconds, 2
            ),
            "actual_minutes": round(
                actual_seconds / 60, 2
            ),
            "difference_seconds": round(
                difference, 2
            ),
            "duration_accuracy_percentage": round(
                max(
                    0,
                    1 - abs(difference) / target_seconds
                ) * 100,
                2
            ),
            "minimum_seconds": minimum_seconds,
            "maximum_seconds": maximum_seconds,
            "within_range": within_range,
            "status": (
                "PASSED"
                if within_range
                else "WARNING"
            )
        }

        print("\n--- AUDIO DURATION REPORT ---")

        print(
            json.dumps(report, indent=4)
        )

        return report