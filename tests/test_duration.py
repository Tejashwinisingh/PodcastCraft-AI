import json

from services.duration_service import DurationService


service = DurationService()

for duration in [1, 6, 15, 30, 60]:

    plan = service.create_plan(duration)

    print(f"\n--- {duration} MINUTE PODCAST ---")

    print(json.dumps(plan, indent=4))

    assert sum(
        chapter["duration_minutes"]
        for chapter in plan["chapters"]
    ) == duration

    assert plan["total_target_words"] == duration * 130

print("\nAll duration planning tests passed.")