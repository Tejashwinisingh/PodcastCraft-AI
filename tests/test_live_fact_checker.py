import json
from agents.fact_checker import FactCheckerAgent


def test_live_fact_checker():

    source = """
    The college library contains 500 books.
    It opens at 9 AM and closes at 5 PM.
    The library has 20 computers.
    """

    script = {
        "title": "College Library",
        "dialogue": [
            {
                "speaker": "Alex",
                "text": "The college library contains 5000 books."
            },
            {
                "speaker": "Sarah",
                "text": "It opens at 7 AM and has 100 computers."
            }
        ]
    }

    agent = FactCheckerAgent()

    result = agent.run(
        script=script,
        source_text=source
    )

    print("\n--- ORIGINAL SCRIPT ---")
    print(json.dumps(script, indent=2))

    print("\n--- VERIFICATION RESULT ---")
    print(json.dumps(result, indent=2))

    if result["approved"]:

        dialogue = " ".join(
            entry["text"]
            for entry in result["corrected_script"]["dialogue"]
        ).lower()

        assert "5000" not in dialogue
        assert "7 am" not in dialogue
        assert "100 computers" not in dialogue

        print("\nIncorrect claims removed or corrected.")

    else:
        assert result["issues"]
        print("\nUnsafe script blocked for human review.")


