from PIL import Image

from services.projector_service import ProjectorService
from services.environment_service import EnvironmentService

projector = ProjectorService()

cases = [
    (
        "solar_system",
        "kids_classroom",
        "cartoon_3d",
        "Our Solar System",
        ["Sun", "Earth", "Mars"]
    ),
    (
        "concept_cards",
        "technology_studio",
        "professional",
        "Artificial Intelligence",
        [
            "Machine Learning",
            "Neural Networks",
            "Data Processing",
            "Automation"
        ]
    ),
    (
        "shapes",
        "kids_classroom",
        "cartoon_3d",
        "Learning Shapes",
        ["Sphere", "Square", "Triangle"]
    ),
    (
        "flowchart",
        "corporate_studio",
        "corporate",
        "Employee Onboarding",
        ["Registration", "Training", "Assessment"]
    )
]

for visual, env, style, title, labels in cases:

    analysis = {
        "environment": env,
        "visual_style": style,
        "topic": title,
        "projector_title": title,
        "key_concepts": labels,
        "visual_objects": labels
    }

    config = EnvironmentService.configure(
        analysis
    )

    scene = {
        "title": title,
        "visual_type": visual,
        "labels": labels
    }

    path = projector.save(
        scene,
        config,
        f"outputs/projector_tests/{visual}.png",
        t=2
    )

    with Image.open(path) as image:
        assert image.size == (960, 540)

    print("PASS:", path)

print("\nALL PROJECTOR TESTS PASSED")
