from unittest.mock import patch

from agents.fact_checker import FactCheckerAgent
from services.voice_config_service import VoiceConfigService

source_text = """
Python is a programming language.
Python supports object-oriented programming.
Objects are instances of classes.
"""

agent = FactCheckerAgent()

for mode in ["male", "female", "dual"]:

    speakers = VoiceConfigService.get_speakers(mode)

    script = {
        "title": "Python Fundamentals",
        "dialogue": [
            {
                "speaker": speakers[0],
                "text": "Python is a programming language."
            },
            {
                "speaker": speakers[-1],
                "text": "Python supports object-oriented programming."
            }
        ]
    }

    with patch.object(
        agent,
        "verify_batch",
        return_value={
            "approved": True,
            "issues": [],
            "dialogue": script["dialogue"]
        }
    ):

        result = agent.run(
            script=script,
            source_text=source_text
        )

    assert result["approved"], result["issues"]

    VoiceConfigService.validate_speakers(
        result["corrected_script"]["dialogue"],
        mode
    )

    print(f"PASS: {mode} fact checker validation")


# Negative test: verifier changes Alex to Sarah.

script = {
    "title": "Python Fundamentals",
    "dialogue": [
        {
            "speaker": "Alex",
            "text": "Python is a programming language."
        },
        {
            "speaker": "Alex",
            "text": "Python supports object-oriented programming."
        }
    ]
}

modified = [
    dict(entry, speaker="Sarah")
    for entry in script["dialogue"]
]

with patch.object(
    agent,
    "verify_batch",
    return_value={
        "approved": True,
        "issues": [],
        "dialogue": modified
    }
):

    result = agent.run(
        script=script,
        source_text=source_text
    )

assert not result["approved"]

print("PASS: Unauthorized speaker changes rejected")

print("\nAll Fact Checker voice-mode tests passed.")
