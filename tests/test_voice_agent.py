import json

from agents.voice_agent import VoiceAgent


def main():

    with open(
        "outputs/verified_script.json",
        encoding="utf-8"
    ) as file:

        script = json.load(file)

    agent = VoiceAgent()

    result = agent.run(script)

    print("\n===== PODCAST RESULT =====\n")

    print(json.dumps(result, indent=4))


if __name__ == "__main__":
    main()