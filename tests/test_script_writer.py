import json

from agents.script_writer import ScriptWriterAgent


def main():

    research_notes = """
    Students of Hostel Block No. 4 requested
    a common refrigerator for storing fruits,
    milk products and essential food items.

    They also requested geysers on every floor
    to ensure adequate hot water facilities.

    The request aims to improve student
    convenience and well-being.

    Source: Page 1.
    """

    agent = ScriptWriterAgent()

    script = agent.run(
        research_notes=research_notes,
        user_prompt="Explain this document in simple English.",
        duration=1
    )

    print("\n===== PODCAST SCRIPT =====\n")

    print("Title:", script["title"])

    for line in script["dialogue"]:

        print(
            f"\n{line['speaker']}: {line['text']}"
        )

    with open(
        "outputs/podcast_script.json",
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            script,
            file,
            indent=4,
            ensure_ascii=False
        )

    print("\nScript saved successfully")


if __name__ == "__main__":
    main()