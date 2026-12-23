import json
from pathlib import Path

from agents.script_writer import ScriptWriterAgent
from backend.schemas import PodcastScript


research_notes = """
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

    agent = ScriptWriterAgent()

    duration = 6

    script = agent.run(
        research_notes=research_notes,
        user_prompt=(
            "Explain Agentic AI to beginners "
            "using a natural educational conversation."
        ),
        duration=duration
    )

    validated_script = PodcastScript.model_validate(
        script
    )

    word_count = sum(
        len(line.text.split())
        for line in validated_script.dialogue
    )

    speakers = {
        line.speaker
        for line in validated_script.dialogue
    }

    # Mandatory structure validation

    assert speakers == {"Alex", "Sarah"}

    assert word_count > 0

    assert validated_script.title.strip()

    assert all(
        line.text.strip()
        for line in validated_script.dialogue
    )

    # Duration quality validation

    target_words = duration * 130

    minimum_words = int(target_words * 0.8)
    maximum_words = int(target_words * 1.2)

    duration_passed = (
        minimum_words <= word_count <= maximum_words
    )

    achievement = word_count / target_words * 100

    estimated_duration = word_count / 130

    # Save generated script

    output_dir = Path("outputs")
    output_dir.mkdir(exist_ok=True)

    output_file = (
        output_dir / "long_podcast_script.json"
    )

    output_file.write_text(
        json.dumps(
            script,
            indent=4,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )

    print("\n--- TEST RESULTS ---")

    print("Title:", script["title"])

    print("Requested duration:", duration, "minutes")

    print(
        "Total dialogue entries:",
        len(script["dialogue"])
    )

    print("Target words:", target_words)

    print("Actual words:", word_count)

    print(
        "Estimated minutes:",
        round(estimated_duration, 2)
    )

    print(
        "Target achievement:",
        f"{achievement:.2f}%"
    )

    print("Speakers:", speakers)

    print("Output file:", output_file)

    print("\n[PASS] Script structure validation")

    if duration_passed:

        print("[PASS] Duration validation")

    else:

        print(
            "[WARNING] Target duration not achieved"
        )

        print(
            f"Expected {minimum_words} "
            f"to {maximum_words} words."
        )

    print("\nScript generation completed successfully.")


if __name__ == "__main__":

    main()