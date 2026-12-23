from PIL import Image

from services.environment_service import EnvironmentService
from agents.host_director_agent import HostDirectorAgent
from services.studio_render_service import StudioRenderService

renderer = StudioRenderService()
director = HostDirectorAgent()

cases = [
    (
        "professional_dual",
        "professional_studio",
        "professional",
        ["Alex", "Sarah"],
        "Artificial Intelligence",
        "concept_cards",
        ["Machine Learning", "Neural Networks"]
    ),
    (
        "kids_female",
        "kids_classroom",
        "cartoon_3d",
        ["Sarah"],
        "Solar System",
        "solar_system",
        ["Sun", "Earth", "Mars"]
    ),
    (
        "corporate_male",
        "corporate_studio",
        "corporate",
        ["Alex"],
        "Employee Onboarding",
        "flowchart",
        ["Registration", "Training", "Assessment"]
    )
]

for name, env, style, speakers, topic, visual, labels in cases:

    analysis = {
        "topic": topic,
        "environment": env,
        "visual_style": style,
        "projector_title": topic,
        "key_concepts": labels,
        "visual_objects": labels
    }

    environment = EnvironmentService.configure(
        analysis
    )

    script = {
        "title": topic,
        "dialogue": [
            {
                "speaker": speaker,
                "text": f"Today we are learning about {topic}."
            }
            for speaker in speakers * 2
        ]
    }

    hosts = director.run(
        script, environment
    )

    scene = {
        "title": topic,
        "visual_type": visual,
        "labels": labels,
        "speaker": speakers[0],
        "subtitle": script["dialogue"][0]["text"]
    }

    path = renderer.save(
        scene,
        environment,
        hosts,
        f"outputs/studio_tests/{name}.png",
        t=1.5
    )

    with Image.open(path) as image:
        assert image.size == (1280, 720)

    print("PASS:", path)

print("\nALL STUDIO RENDERING TESTS PASSED")
