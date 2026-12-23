import json
from pathlib import Path

from agents.visual_planning_agent import (
    VisualPlanningAgent
)

agent = VisualPlanningAgent()

script = {
    "title": "Exploring the Solar System",
    "dialogue": [
        {
            "speaker": "Sarah",
            "text": "Welcome to our solar system lesson."
        },
        {
            "speaker": "Sarah",
            "text": "The Sun is a star at the center of our solar system."
        },
        {
            "speaker": "Sarah",
            "text": "Earth revolves around the Sun."
        },
        {
            "speaker": "Sarah",
            "text": "The Moon revolves around the Earth."
        },
        {
            "speaker": "Sarah",
            "text": "Let us remember the Sun, Earth and Moon."
        }
    ]
}

analysis = {
    "topic": "Solar System",
    "environment": "kids_classroom",
    "visual_style": "cartoon_3d"
}

result = agent.run(script, analysis)

assert result["total_scenes"] == 5

for index, scene in enumerate(result["scenes"]):

    assert scene["segment_id"] == index
    assert scene["speaker"] == "Sarah"
    assert scene["subtitle"] == (
        script["dialogue"][index]["text"]
    )

    print("\nScene:", index + 1)
    print("Title:", scene["title"])
    print("Visual:", scene["visual_type"])
    print("Animation:", scene["animation"])
    print("Camera:", scene["camera"])
    print("Labels:", scene["labels"])

output = Path("outputs/visual_plan_test.json")
output.parent.mkdir(parents=True, exist_ok=True)

output.write_text(
    json.dumps(result, indent=4),
    encoding="utf-8"
)

print("\nSaved:", output)
print("PASS: Visual Planning Agent")
