import json
from pathlib import Path

from services.duration_optimizer import DurationOptimizer
from backend.schemas import PodcastScript


def main():

    input_path = Path(
        "outputs/verified_long_script.json"
    )

    data = json.loads(
        input_path.read_text(encoding="utf-8")
    )

    assert data["approved"] is True

    script = data["corrected_script"]

    optimizer = DurationOptimizer()

    result = optimizer.run(
        script=script,
        duration=6
    )

    optimized_script = result["script"]

    PodcastScript.model_validate(
        optimized_script
    )

    original_speakers = [
        entry["speaker"]
        for entry in script["dialogue"]
    ]

    optimized_speakers = [
        entry["speaker"]
        for entry in optimized_script["dialogue"]
    ]

    assert original_speakers == optimized_speakers

    assert script["title"] == optimized_script["title"]

    assert all(
        entry["text"].strip()
        for entry in optimized_script["dialogue"]
    )

    initial = result["initial_report"]

    final = result["final_report"]

    initial_difference = abs(
        initial["actual_words"]
        - initial["target_words"]
    )

    final_difference = abs(
        final["actual_words"]
        - final["target_words"]
    )

    assert final_difference <= initial_difference

    output_path = Path(
        "outputs/optimized_podcast_script.json"
    )

    output_path.write_text(
        json.dumps(
            result,
            indent=4,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )

    print("\n--- OPTIMIZER TEST RESULTS ---")

    print(
        "Original words:",
        initial["actual_words"]
    )

    print(
        "Optimized words:",
        final["actual_words"]
    )

    print(
        "Target words:",
        final["target_words"]
    )

    print(
        "Estimated duration:",
        final["estimated_duration"],
        "minutes"
    )

    print(
        "Requires fact check:",
        result["requires_fact_check"]
    )

    print("[PASS] Speaker order preserved")

    print("[PASS] Script structure validated")

    print("[PASS] Duration did not worsen")

    if final["within_range"]:

        print("[PASS] Duration within tolerance")

    else:

        print("[WARNING] Duration outside tolerance")

    print("Output saved:", output_path)


if __name__ == "__main__":

    main()