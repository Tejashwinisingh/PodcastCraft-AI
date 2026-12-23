import json
from pathlib import Path

from agents.supervisor import SupervisorAgent


def main():

    supervisor = SupervisorAgent()

    try:

        result = supervisor.run(
            file_path="uploads/sample.pdf",
            user_prompt=(
                "Create an engaging educational podcast "
                "explaining the main points of this document "
                "in simple English."
            ),
            duration=1
        )

        print("\n===== FINAL WORKFLOW RESULT =====")

        print(json.dumps(result, indent=4))

        output_path = Path(
            "outputs/supervisor_result.json"
        )

        output_path.write_text(
            json.dumps(
                result,
                indent=4,
                ensure_ascii=False
            ),
            encoding="utf-8"
        )

        print("\nResult saved:", output_path)

        if result["status"] == "COMPLETED":

            print(
                "Podcast:",
                result["audio"]["mp3_path"]
            )

    finally:

        supervisor.close()


if __name__ == "__main__":
    main()