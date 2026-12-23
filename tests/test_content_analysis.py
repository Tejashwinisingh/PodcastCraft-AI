import json

from agents.content_analysis_agent import (
    ContentAnalysisAgent
)

agent = ContentAnalysisAgent()

cases = [
    {
        "name": "Professional Podcast",
        "mode": "podcast",
        "grade": None,
        "style": "professional",
        "script": {
            "title": "Artificial Intelligence",
            "dialogue": [
                {
                    "speaker": "Alex",
                    "text": (
                        "Today we discuss artificial "
                        "intelligence in business."
                    )
                },
                {
                    "speaker": "Sarah",
                    "text": (
                        "Machine learning helps analyze "
                        "data and identify patterns."
                    )
                }
            ]
        }
    },
    {
        "name": "Kids Classroom",
        "mode": "classroom",
        "grade": "Class 5",
        "style": "cartoon_3d",
        "script": {
            "title": "Solar System",
            "dialogue": [
                {
                    "speaker": "Sarah",
                    "text": (
                        "The Sun is a star. Earth "
                        "revolves around the Sun."
                    )
                },
                {
                    "speaker": "Sarah",
                    "text": (
                        "The Moon revolves around "
                        "the Earth."
                    )
                }
            ]
        }
    },
    {
        "name": "Enterprise Training",
        "mode": "enterprise",
        "grade": None,
        "style": "corporate",
        "script": {
            "title": "Employee Onboarding",
            "dialogue": [
                {
                    "speaker": "Alex",
                    "text": (
                        "New employees must complete "
                        "security awareness training."
                    )
                },
                {
                    "speaker": "Alex",
                    "text": (
                        "Employees should protect "
                        "confidential company information."
                    )
                }
            ]
        }
    }
]

for case in cases:

    print("\n" + "=" * 50)
    print(case["name"])
    print("=" * 50)

    result = agent.run(
        script=case["script"],
        studio_mode=case["mode"],
        grade=case["grade"]
    )

    print(json.dumps(result, indent=4))

    assert result["visual_style"] == case["style"]

    if case["mode"] == "classroom":
        assert result["environment"] == "kids_classroom"

    if case["mode"] == "enterprise":
        assert result["environment"] == "corporate_studio"

    print("PASS:", case["name"])

print("\nALL CONTENT ANALYSIS TESTS PASSED")
