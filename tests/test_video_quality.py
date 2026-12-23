from pathlib import Path

from PIL import Image, ImageChops, ImageOps

from agents.host_director_agent import HostDirectorAgent
from services.environment_service import EnvironmentService
from services.presentation_planner import analyze, plan
from services.studio_render_service import StudioRenderService
from backend import config


SCRIPT = {
    "title": "Understanding AI: Machine Learning, Deep Learning, and NLP",
    "dialogue": [
        {
            "speaker": "Alex",
            "text": (
                "Hello everyone. In today's episode, we're diving into "
                "artificial intelligence."
            ),
        },
        {
            "speaker": "Sarah",
            "text": "Machine learning is a subset of AI that learns from data.",
        },
        {
            "speaker": "Alex",
            "text": "Deep learning uses neural networks to process data.",
        },
        {
            "speaker": "Sarah",
            "text": "Natural language processing helps classify text.",
        },
    ],
}


def test_introduction_and_projector_labels_use_topic_concepts():
    analysis = analyze(SCRIPT, "podcast")
    scenes = plan(SCRIPT, analysis)["scenes"]

    assert scenes[0]["title"] == SCRIPT["title"]
    assert scenes[0]["labels"] == [SCRIPT["title"]]
    assert "hello" not in " ".join(analysis["key_concepts"]).lower()
    assert "everyone" not in " ".join(analysis["key_concepts"]).lower()
    assert scenes[1]["labels"] == ["Machine learning", "AI"]
    assert scenes[2]["visual_type"] == "network"
    assert scenes[2]["labels"][:2] == ["Deep learning", "neural networks"]
    assert scenes[3]["labels"] == ["Natural language processing"]


def test_dual_professional_scene_uses_integrated_studio_plate():
    analysis = analyze(SCRIPT, "podcast")
    environment = EnvironmentService.configure(analysis)
    hosts = HostDirectorAgent().run(SCRIPT, environment)
    scene = plan(SCRIPT, analysis)["scenes"][0]
    studio_image = (
        Path(__file__).resolve().parents[1]
        / "assets/studio/podcast_studio.webp"
    )

    rendered = StudioRenderService().render(
        scene,
        environment,
        hosts,
        studio_image=studio_image,
        studio_face_frames={},
    )

    with Image.open(studio_image) as source:
        expected = ImageOps.fit(
            source.convert("RGB"),
            (config.VIDEO_WIDTH, config.VIDEO_HEIGHT),
            method=Image.Resampling.LANCZOS,
        )

    assert rendered.size == (config.VIDEO_WIDTH, config.VIDEO_HEIGHT)
    # The studio plate remains intact outside its embedded wall display.
    assert ImageChops.difference(
        rendered.crop((0, 0, 80, 80)),
        expected.crop((0, 0, 80, 80)),
    ).getbbox() is None


def test_integrated_photo_has_no_synthetic_mouth_motion_without_model_frames():
    analysis = analyze(SCRIPT, "podcast")
    environment = EnvironmentService.configure(analysis)
    hosts = HostDirectorAgent().run(SCRIPT, environment)
    scene = dict(plan(SCRIPT, analysis)["scenes"][0])
    scene["speaker"] = "Alex"
    studio_image = (
        Path(__file__).resolve().parents[1]
        / "assets/studio/podcast_studio.webp"
    )
    renderer = StudioRenderService()

    first = renderer.render(
        scene, environment, hosts, speech_level=1.0,
        viseme_pose=(1.85, 0.48), studio_image=studio_image,
        studio_face_frames={},
    )
    second = renderer.render(
        scene, environment, hosts, speech_level=0.0,
        viseme_pose=(0.12, 0.95), studio_image=studio_image,
        studio_face_frames={},
    )

    assert ImageChops.difference(first, second).getbbox() is None


def test_single_host_layout_renders_directly_at_configured_size():
    renderer = StudioRenderService()
    environment = {
        "environment": "kids_classroom",
        "name": "Kids Classroom",
        "host_style": "cartoon_3d",
        "accent": "#2563EB",
        "background": "#FFF7ED",
        "floor": "#FDE68A",
    }
    hosts = {
        "hosts": [{"name": "Sarah", "gender": "female", "avatar": "assets/avatars/sarah.png"}]
    }
    scene = {
        "title": "Solar System",
        "visual_type": "shapes",
        "labels": ["Sun", "Earth"],
        "speaker": "Sarah",
        "subtitle": "The Sun is a star.",
    }

    frame = renderer.render(scene, environment, hosts, t=0.5)

    assert frame.size == (config.VIDEO_WIDTH, config.VIDEO_HEIGHT)


def test_static_projector_frame_is_cached():
    renderer = StudioRenderService()
    scene = {"title": "Topic", "visual_type": "concept_cards", "labels": ["One"]}
    environment = {"name": "Studio", "host_style": "professional", "accent": "#2563EB"}
    first = renderer.render_projector(scene, environment, 0, (440, 253))
    second = renderer.render_projector(scene, environment, 2, (440, 253))

    assert first is second
    assert first.size == (440, 253)
