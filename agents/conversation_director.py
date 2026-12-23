
import json
import re
from pathlib import Path

import soundfile as sf
from loguru import logger


class ConversationDirector:

    SAMPLE_RATE = 24000
    PAUSE_DURATION = 0.4

    SEGMENT_PATTERN = re.compile(
        r"^(\d+)_(Alex|Sarah)\.wav$"
    )

    def __init__(self):

        self.pause_samples = int(
            self.SAMPLE_RATE * self.PAUSE_DURATION
        )

    def get_segments(self, segments_dir):

        segments_dir = Path(segments_dir)

        if not segments_dir.is_dir():
            raise FileNotFoundError(
                "Audio segments directory not found"
            )

        segments = []

        for path in segments_dir.glob("*.wav"):

            match = self.SEGMENT_PATTERN.fullmatch(
                path.name
            )

            if not match:
                raise ValueError(
                    f"Invalid segment name: {path.name}"
                )

            segments.append({
                "index": int(match.group(1)),
                "speaker": match.group(2),
                "path": path
            })

        segments.sort(
            key=lambda item: item["index"]
        )

        if not segments:
            raise ValueError("No audio segments found")

        indices = [
            item["index"] for item in segments
        ]

        if indices != list(
            range(1, len(segments) + 1)
        ):
            raise ValueError(
                "Missing or duplicate audio segments"
            )

        return segments

    def run(self, segments_dir):

        segments_dir = Path(segments_dir).resolve()

        segments = self.get_segments(segments_dir)

        timeline = []

        current_sample = 0

        for index, segment in enumerate(segments):

            audio_info = sf.info(
                str(segment["path"])
            )

            if audio_info.samplerate != self.SAMPLE_RATE:
                raise ValueError("Sample rate mismatch")

            if audio_info.channels != 1:
                raise ValueError("Expected mono audio")

            if audio_info.frames <= 0:
                raise ValueError("Empty audio segment")

            speaker = segment["speaker"]

            listener = (
                "Sarah" if speaker == "Alex" else "Alex"
            )

            start_sample = current_sample

            end_sample = (
                start_sample + audio_info.frames
            )

            timeline.append({
                "segment_id": segment["index"],
                "type": "dialogue",
                "speaker": speaker,
                "listener": listener,
                "audio_path": str(segment["path"]),
                "start_sample": start_sample,
                "end_sample": end_sample,
                "start_time": start_sample / self.SAMPLE_RATE,
                "end_time": end_sample / self.SAMPLE_RATE,
                "duration": audio_info.frames / self.SAMPLE_RATE,
                "host_states": {
                    speaker: "speaking",
                    listener: "listening"
                }
            })

            current_sample = end_sample

            if index < len(segments) - 1:

                pause_end = (
                    current_sample + self.pause_samples
                )

                timeline.append({
                    "type": "pause",
                    "speaker": None,
                    "start_sample": current_sample,
                    "end_sample": pause_end,
                    "start_time": current_sample / self.SAMPLE_RATE,
                    "end_time": pause_end / self.SAMPLE_RATE,
                    "duration": self.PAUSE_DURATION,
                    "host_states": {
                        "Alex": "idle",
                        "Sarah": "idle"
                    }
                })

                current_sample = pause_end

        # Verify against the original merged WAV.
        merged_audio = segments_dir.parent / "podcast.wav"

        if not merged_audio.is_file():
            raise FileNotFoundError(
                "Merged podcast.wav not found"
            )

        merged_info = sf.info(str(merged_audio))

        if (
            merged_info.samplerate != self.SAMPLE_RATE
            or merged_info.channels != 1
            or merged_info.frames != current_sample
        ):
            raise RuntimeError(
                "Timeline does not match merged audio"
            )

        result = {
            "agent": "Conversation Director",
            "status": "COMPLETED",
            "sample_rate": self.SAMPLE_RATE,
            "total_segments": len(segments),
            "total_events": len(timeline),
            "total_samples": current_sample,
            "total_duration": (
                current_sample / self.SAMPLE_RATE
            ),
            "pause_duration": self.PAUSE_DURATION,
            "timeline_validated": True,
            "timeline": timeline
        }

        output_path = (
            segments_dir.parent
            / "conversation_timeline.json"
        )

        temporary_path = output_path.with_suffix(".tmp")

        temporary_path.write_text(
            json.dumps(result, indent=4),
            encoding="utf-8"
        )

        temporary_path.replace(output_path)

        logger.info(
            "[Conversation Director] {} segments, "
            "{:.2f}s, timeline validated",
            len(segments),
            result["total_duration"]
        )

        return result
