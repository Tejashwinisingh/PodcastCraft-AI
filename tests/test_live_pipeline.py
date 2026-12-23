import json
from pathlib import Path

from agents.supervisor import SupervisorAgent


def test_live_pipeline():

    supervisor = SupervisorAgent()

    try:

        result = supervisor.run(
            file_path="data/test_documents/library_test.pdf",
            user_prompt=(
                "Create an engaging conversation between "
                "Alex and Sarah about the college library. "
                "Use only information from the document. "
                "Do not invent facts or page references."
            ),
            duration=1
        )

        print("\n--- FINAL PIPELINE RESULT ---")
        print(json.dumps(result, indent=2))

        Path("outputs").mkdir(exist_ok=True)

        Path(
            "outputs/live_pipeline_report.json"
        ).write_text(
            json.dumps(result, indent=2),
            encoding="utf-8"
        )

        assert result["status"] == "COMPLETED", result

        assert result["fact_check"]["approved"] is True

        assert not result["fact_check"]["issues"]

        assert result["total_pages"] == 1

        assert result["total_chunks"] > 0

        speakers = {
            entry["speaker"]
            for entry in result["script"]["dialogue"]
        }

        assert speakers == {"Alex", "Sarah"}

        audio_path = Path(result["audio"]["mp3_path"])

        assert audio_path.is_file()

        assert audio_path.stat().st_size > 0

        print("\n--- PIPELINE SUCCESS ---")
        print("Audio:", audio_path)
        print("Execution time:", result["execution_time"])
        print("Fact checking: APPROVED")

    finally:

        supervisor.close()
