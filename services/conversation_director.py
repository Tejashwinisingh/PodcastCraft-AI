import json
import re
from pathlib import Path

import soundfile as sf
from loguru import logger


class ConversationDirector:

    SAMPLE_RATE = 24000
    PAUSE_DURATION = 0.4
    SPEAKERS = ("Alex", "Sarah")

    SEGMENT_PATTERN = re.compile(
        r"^(\d+)_(Alex|Sarah)\.wav$"
    )

    def run(self, job_dir):

        job_dir = Path(job_dir).resolve()
        segments_dir = job_dir / "segments"

        if not segments_dir.is_dir():
            raise FileNotFoundError(
                f"Segments directory missing: {segments_dir}"
            )

        segments = []

        for path in segments_dir.glob("*.wav"):

            match = self.SEGMENT_PATTERN.fullmatch(path.name)

            if not match:
                raise ValueError(
                    f"Invalid segment filename: {path.name}"
                )

            segments.append((
                int(match.group(1)),
                match.group(2),
                path
            ))

        segments.sort(key=lambda item: item[0])

        if not segments:
            raise ValueError("No audio segments found.")

        indices = [item[0] for item in segments]

        if indices != list(range(1, len(segments) + 1)):
            raise ValueError(
                "Missing or duplicate segment indices."
            )

        timeline = []
        cursor = 0

        pause_samples = int(
            self.SAMPLE_RATE * self.PAUSE_DURATION
        )

        for position, (index, speaker, path) in enumerate(segments):

            info = sf.info(str(path))

            if info.samplerate != self.SAMPLE_RATE:
                raise ValueError(
                    f"Invalid sample rate: {path.name}"
                )

            if info.channels != 1 or info.frames <= 0:
                raise ValueError(
                    f"Invalid audio segment: {path.name}"
                )

            listener = next(
                name for name in self.SPEAKERS
                if name != speaker
            )

            start = cursor
            end = start + info.frames

            timeline.append({
                "segment_id": index,
                "type": "dialogue",
                "speaker": speaker,
                "listener": listener,
                "audio_path": str(path),
                "start_sample": start,
                "end_sample": end,
                "start_time": round(start / self.SAMPLE_RATE, 6),
                "end_time": round(end / self.SAMPLE_RATE, 6),
                "duration": round(
                    info.frames / self.SAMPLE_RATE, 6
                ),
                "host_states": {
                    speaker: "speaking",
                    listener: "listening"
                }
            })

            cursor = end

            if position < len(segments) - 1:

                timeline.append({
                    "type": "pause",
                    "speaker": None,
                    "start_sample": cursor,
                    "end_sample": cursor + pause_samples,
                    "start_time": round(
                        cursor / self.SAMPLE_RATE, 6
                    ),
                    "end_time": round(
                        (cursor + pause_samples)
                        / self.SAMPLE_RATE, 6
                    ),
                    "duration": self.PAUSE_DURATION,
                    "host_states": {
                        "Alex": "listening",
                        "Sarah": "listening"
                    }
                })

                cursor += pause_samples

        merged_audio = job_dir / "podcast.wav"

        if not merged_audio.is_file():
            raise FileNotFoundError("Merged podcast.wav missing.")

        merged_info = sf.info(str(merged_audio))

        if (
            merged_info.samplerate != self.SAMPLE_RATE
            or merged_info.channels != 1
            or merged_info.frames != cursor
        ):
            raise ValueError(
                "Timeline does not match merged podcast audio."
            )

        result = {
            "job_id": job_dir.name,
            "status": "COMPLETED",
            "sample_rate": self.SAMPLE_RATE,
            "total_segments": len(segments),
            "total_samples": cursor,
            "total_duration": round(
                cursor / self.SAMPLE_RATE, 6
            ),
            "audio_path": str(merged_audio),
            "timeline": timeline
        }

        output_path = job_dir / "conversation_timeline.json"

        with output_path.open("w", encoding="utf-8") as file:
            json.dump(result, file, indent=4)

        logger.info(
            "[Conversation Director] Generated {} segments, {} seconds",
            len(segments),
            result["total_duration"]
        )

        return result
