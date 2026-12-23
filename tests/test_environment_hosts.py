from services.environment_service import EnvironmentService
from agents.host_director_agent import HostDirectorAgent


director = HostDirectorAgent()

cases = [
    ("professional_studio", "professional", ["Alex"]),
    ("kids_classroom", "cartoon_3d", ["Sarah"]),
    ("professional_studio", "professional", ["Alex", "Sarah"]),
    ("corporate_studio", "corporate", ["Alex"]),
    ("academic_classroom", "academic", ["Sarah"]),
    ("technology_studio", "professional", ["Alex", "Sarah"]),
    ("research_studio", "professional", ["Alex", "Sarah"])
]

for environment, style, speakers in cases:

    analysis = {
        "environment": environment,
        "visual_style": style,
        "topic": "Sample Topic",
        "projector_title": "Introduction",
        "key_concepts": ["Concept One"],
        "visual_objects": ["Diagram"]
    }

    config = EnvironmentService.configure(analysis)

    script = {
        "title": "Sample Presentation",
        "dialogue": [
            {
                "speaker": speaker,
                "text": "Welcome to this presentation."
            }
            for speaker in speakers * 2
        ]
    }

    result = director.run(script, config)

    expected = (
        "dual" if len(speakers) == 2
        else "male" if speakers[0] == "Alex"
        else "female"
    )

    assert result["voice_mode"] == expected
    assert result["host_count"] == len(speakers)
    assert config["projector_config"]["enabled"]
    assert config["host_style"] == style

    print(
        "PASS:",
        environment,
        "| Mode:", result["voice_mode"],
        "| Hosts:", result["host_count"],
        "| Projector: Enabled"
    )

print("\nALL ENVIRONMENT AND HOST TESTS PASSED")
