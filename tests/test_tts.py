from services.tts_service import TTSService


def main():

    tts = TTSService()

    tts.generate_audio(
        text=(
            "Hello everyone! Welcome to "
            "PodcastCraft AI. I am Alex."
        ),
        speaker="Alex",
        output_path="outputs/alex_test.wav"
    )

    tts.generate_audio(
        text=(
            "Hello Alex! I am Sarah. "
            "Today we are exploring artificial intelligence."
        ),
        speaker="Sarah",
        output_path="outputs/sarah_test.wav"
    )

    print("\nBoth audio files generated successfully")


if __name__ == "__main__":
    main()