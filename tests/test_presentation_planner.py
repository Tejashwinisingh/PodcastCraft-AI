from services.presentation_planner import (
    analyze,
    hints_from_prompt,
    plan,
)


def script(title, lines):
    return {
        "title": title,
        "dialogue": [
            {"speaker": speaker, "text": text}
            for speaker, text in lines
        ],
    }


def test_kids_grade_selects_cartoon_classroom():
    analysis = analyze(
        script("Plants", [("Sarah", "A plant needs water and sunlight.")]),
        studio_mode="classroom",
        grade="Class 3",
    )
    assert analysis["environment"] == "kids_classroom"
    assert analysis["visual_style"] == "cartoon_3d"


def test_academic_grade_selects_academic_room():
    analysis = analyze(
        script("Cells", [("Alex", "A plant cell has a cell wall.")]),
        studio_mode="classroom",
        grade="Class 9",
    )
    assert analysis["environment"] == "academic_classroom"
    assert analysis["visual_style"] == "academic"


def test_enterprise_mode():
    analysis = analyze(
        script("Welcome", [("Alex", "New employees complete onboarding.")]),
        studio_mode="enterprise",
    )
    assert analysis["environment"] == "corporate_studio"
    assert analysis["audience"] == "employees"


def test_solar_scene_uses_only_named_bodies():
    source = script("Space", [
        ("Sarah", "The Earth orbits the Sun."),
        ("Sarah", "A lion is a large cat."),
    ])
    analysis = analyze(source, "classroom", "Class 2")
    scenes = plan(source, analysis)["scenes"]
    assert scenes[0]["visual_type"] == "solar_system"
    assert scenes[0]["labels"] == ["Sun", "Earth"]
    assert "Mars" not in scenes[0]["labels"]
    assert scenes[1]["visual_type"] == "animals"
    assert scenes[1]["labels"] == ["Lion", "Cat"]


def test_chart_requires_numbers_in_the_line():
    source = script("Report", [
        ("Alex", "Revenue was 20 and cost was 5."),
        ("Sarah", "The team improved the process."),
    ])
    analysis = analyze(source, "enterprise")
    scenes = plan(source, analysis)["scenes"]
    assert scenes[0]["visual_type"] == "chart"
    assert scenes[0]["labels"] == ["20", "5"]
    assert scenes[1]["visual_type"] != "chart"


def test_prompt_hints():
    mode, grade = hints_from_prompt("Studio: classroom\nGrade: Class 5\n")
    assert mode == "classroom"
    assert grade == "Class 5"
    mode, _grade = hints_from_prompt("Training Type: Onboarding\n")
    assert mode == "enterprise"


def test_unsupported_grade_is_rejected():
    try:
        analyze(
            script("Topic", [("Alex", "Hello there.")]),
            "classroom",
            "college",
        )
    except ValueError as error:
        assert "grade" in str(error).lower()
    else:
        raise AssertionError("Expected an unsupported grade to fail")


if __name__ == "__main__":
    for item in list(globals().values()):
        if callable(item) and getattr(item, "__name__", "").startswith("test_"):
            item()
            print("PASS", item.__name__)
    print("ALL PRESENTATION PLANNER TESTS PASSED")
