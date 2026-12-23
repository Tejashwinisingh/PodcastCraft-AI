import json
from pathlib import Path

from agents.fact_checker import FactCheckerAgent
from backend.schemas import PodcastScript


SOURCE_TEXT = """
Agentic AI refers to AI systems that can pursue goals,
plan actions, use tools and evaluate their results.

An AI agent typically includes a language model,
instructions, tools, memory and an execution loop.

Planning helps an agent divide complex tasks into
smaller manageable steps.

Tools allow agents to interact with external systems,
APIs, databases and applications.

Memory can preserve useful information across
different stages of an execution.

Retrieval-Augmented Generation, or RAG, retrieves
relevant information from a knowledge source before
generating a response.

Multi-agent systems divide responsibilities among
specialized agents.

A supervisor agent coordinates the execution of
multiple specialized agents.

Validation checks whether generated outputs satisfy
the required structure and business rules.

Audit logging records important events during
agent execution.

Monitoring helps identify failures, execution time
and system performance.

Human oversight is important when agents encounter
uncertainty or perform sensitive operations.

Agentic AI can be applied to document processing,
research assistance and workflow automation.
"""


def main():

    script_path = Path(
        "outputs/long_podcast_script.json"
    )

    if not script_path.exists():

        raise FileNotFoundError(
            "Generate the long podcast script first."
        )

    script = json.loads(
        script_path.read_text(encoding="utf-8")
    )

    agent = FactCheckerAgent()

    batches = agent.create_batches(
        script["dialogue"]
    )

    print("\n--- BATCH INFORMATION ---")

    print("Total batches:", len(batches))

    assert batches

    for index, batch in enumerate(batches, start=1):

        word_count = sum(
            len(entry["text"].split())
            for entry in batch
        )

        assert word_count <= agent.MAX_BATCH_WORDS

        assert len(batch) <= agent.MAX_BATCH_ENTRIES

        print(
            f"Batch {index}: "
            f"{len(batch)} entries, "
            f"{word_count} words"
        )

    # Verify that batching preserves all words.

    original_words = " ".join(
        entry["text"]
        for entry in script["dialogue"]
    ).split()

    batched_words = " ".join(
        entry["text"]
        for batch in batches
        for entry in batch
    ).split()

    assert original_words == batched_words

    print("\n[PASS] Batch creation validation")

    # Run factual verification.

    result = agent.run(
        script=script,
        source_text=SOURCE_TEXT
    )

    assert isinstance(result["approved"], bool)

    assert isinstance(result["issues"], list)

    # Validate the returned script.

    verified_script = PodcastScript.model_validate(
        result["corrected_script"]
    )

    speakers = {
        entry.speaker
        for entry in verified_script.dialogue
    }

    assert speakers == {"Alex", "Sarah"}

    assert all(
        entry.text.strip()
        for entry in verified_script.dialogue
    )

    if result["approved"]:

        assert not result["issues"]

        output_path = Path(
            "outputs/verified_long_script.json"
        )

    else:

        assert result["issues"]

        output_path = Path(
            "outputs/long_script_review_required.json"
        )

    output_path.write_text(
        json.dumps(
            result,
            indent=4,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )

    print("\n--- TEST RESULTS ---")

    print("Approved:", result["approved"])

    print("Total batches:", len(batches))

    print("Total issues:", len(result["issues"]))

    print("Speakers:", speakers)

    print("Output:", output_path)

    for issue in result["issues"]:

        print("Issue:", issue)

    print("\n[PASS] Response structure validation")

    if result["approved"]:

        print("[PASS] Agent approved the script")

    else:

        print(
            "[REVIEW REQUIRED] Factual verification"
        )

    print("\nFact Checker test completed.")


if __name__ == "__main__":

    main()