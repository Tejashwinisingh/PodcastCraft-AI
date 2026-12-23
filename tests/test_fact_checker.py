import json

from agents.fact_checker import FactCheckerAgent
from services.pdf_service import PDFService


def main():

    pdf_service = PDFService()

    document = pdf_service.extract_text(
        "uploads/sample.pdf"
    )

    with open(
        "outputs/podcast_script.json",
        encoding="utf-8"
    ) as file:

        script = json.load(file)

    agent = FactCheckerAgent()

    result = agent.run(
        script=script,
        source_text=document["full_text"]
    )

    print("\n===== FACT CHECK RESULT =====")

    print("Approved:", result["approved"])

    verified_script = result["corrected_script"]

    for line in verified_script["dialogue"]:

        print(
            f"\n{line['speaker']}: {line['text']}"
        )

    with open(
        "outputs/verified_script.json",
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            verified_script,
            file,
            indent=4,
            ensure_ascii=False
        )

    print("\nVerified script saved successfully")


if __name__ == "__main__":
    main()