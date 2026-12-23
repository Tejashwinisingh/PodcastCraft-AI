import soundfile as sf


from services.viseme_service import attach_timing

class TimelineService:

    SAMPLE_RATE = 24000
    PAUSE_SECONDS = 0.4

    @classmethod
    def build(cls, dialogue, audio_files):

        if len(dialogue) != len(audio_files):
            raise ValueError("Dialogue and audio count mismatch")

        timeline = []
        cursor = 0
        pause = int(cls.SAMPLE_RATE * cls.PAUSE_SECONDS)

        for index, (line, path) in enumerate(
            zip(dialogue, audio_files)
        ):

            info = sf.info(str(path))

            if info.samplerate != cls.SAMPLE_RATE:
                raise ValueError("Sample rate mismatch")

            if info.channels != 1 or info.frames <= 0:
                raise ValueError("Invalid audio segment")

            speaker = (
                line["speaker"]
                if isinstance(line, dict)
                else line.speaker
            )

            if speaker not in ("Alex", "Sarah"):
                raise ValueError("Unknown speaker")

            start = cursor
            end = start + info.frames

            timeline.append({
                "segment": index + 1,
                "speaker": speaker,
                "start_sample": start,
                "end_sample": end,
                "start_seconds": start / cls.SAMPLE_RATE,
                "end_seconds": end / cls.SAMPLE_RATE,
                "duration": info.frames / cls.SAMPLE_RATE
            })

            attach_timing(timeline[-1], path, cls.SAMPLE_RATE)

            cursor = end

            if index < len(audio_files) - 1:
                cursor += pause

        return {
            "sample_rate": cls.SAMPLE_RATE,
            "total_samples": cursor,
            "duration": cursor / cls.SAMPLE_RATE,
            "segments": timeline
        }
