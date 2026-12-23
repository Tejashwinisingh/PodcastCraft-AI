import json
import math

from pydantic import BaseModel

from backend.schemas import PodcastScript, Dialogue
from services.llm_service import LLMService


class OptimizedBatch(BaseModel):

    dialogue: list[Dialogue]


class DurationOptimizer:

    WORDS_PER_MINUTE = 130
    TOLERANCE = 0.10

    MAX_BATCH_WORDS = 250
    MAX_BATCH_ENTRIES = 6

    MAX_PASSES = 2

    def __init__(self):

        self.llm = LLMService()

        self.system_prompt = """
You are a professional podcast script editor.

Adjust the length of podcast dialogue.

Rules:

1. Preserve factual meaning.
2. Preserve speaker order.
3. Preserve dialogue entry count.
4. Never invent facts or statistics.
5. Remove unnecessary repetition.
6. Maintain natural conversational flow.
7. Preserve important information.
8. When expanding, use only explanations
   supported by the existing dialogue.
9. Never add unsupported information
   simply to reach a word target.
10. Return valid JSON.
"""

    def count_words(self, dialogue):

        return sum(
            len(entry["text"].split())
            for entry in dialogue
        )

    def get_duration_report(
        self,
        dialogue,
        duration
    ):

        target_words = (
            duration * self.WORDS_PER_MINUTE
        )

        actual_words = self.count_words(
            dialogue
        )

        minimum_words = math.ceil(
            target_words * (1 - self.TOLERANCE)
        )

        maximum_words = math.floor(
            target_words * (1 + self.TOLERANCE)
        )

        within_range = (
            minimum_words
            <= actual_words
            <= maximum_words
        )

        return {
            "requested_duration": duration,
            "target_words": target_words,
            "actual_words": actual_words,
            "minimum_words": minimum_words,
            "maximum_words": maximum_words,
            "estimated_duration": round(
                actual_words / self.WORDS_PER_MINUTE,
                2
            ),
            "achievement_percentage": round(
                actual_words / target_words * 100,
                2
            ),
            "within_range": within_range
        }

    def create_batches(self, dialogue):

        batches = []
        current_batch = []
        current_words = 0

        for entry in dialogue:

            word_count = len(
                entry["text"].split()
            )

            if word_count > self.MAX_BATCH_WORDS:

                raise ValueError(
                    "Dialogue entry exceeds batch limit."
                )

            if current_batch and (
                current_words + word_count
                > self.MAX_BATCH_WORDS
                or len(current_batch)
                >= self.MAX_BATCH_ENTRIES
            ):

                batches.append(current_batch)

                current_batch = []
                current_words = 0

            current_batch.append(entry.copy())

            current_words += word_count

        if current_batch:

            batches.append(current_batch)

        return batches

    def optimize_batch(
        self,
        batch,
        target_words,
        batch_number
    ):

        original_words = self.count_words(batch)

        target_words = max(
            len(batch),
            min(
                target_words,
                self.MAX_BATCH_WORDS
            )
        )

        if original_words == target_words:

            return batch

        action = (
            "COMPRESS"
            if original_words > target_words
            else "EXPAND"
        )

        print(
            f"[Duration Optimizer] "
            f"Batch {batch_number}: {action}"
        )

        print(
            f"Current: {original_words} words | "
            f"Target: {target_words} words"
        )

        prompt = f"""
TASK: {action} the podcast dialogue.

CURRENT WORD COUNT:
{original_words}

TARGET WORD COUNT:
{target_words}

ORIGINAL DIALOGUE:

{json.dumps(batch, ensure_ascii=False)}

Preserve every speaker position.

Preserve the number of dialogue entries.

Remove repetition when compressing.

When expanding, explain existing information
without introducing new factual claims.

Keep the conversation natural.

Return only valid JSON.
"""

        try:

            response = self.llm.generate(
                prompt=prompt,
                system_prompt=self.system_prompt,
                temperature=0.2,
                output_format=(
                    OptimizedBatch.model_json_schema()
                )
            )

            result = (
                OptimizedBatch.model_validate_json(
                    response
                )
            )

            optimized = [
                entry.model_dump()
                for entry in result.dialogue
            ]

            original_speakers = [
                entry["speaker"]
                for entry in batch
            ]

            optimized_speakers = [
                entry["speaker"]
                for entry in optimized
            ]

            if original_speakers != optimized_speakers:

                raise ValueError(
                    "Speaker order or entry count changed."
                )

            if any(
                not entry["text"].strip()
                for entry in optimized
            ):

                raise ValueError(
                    "Empty dialogue detected."
                )

            optimized_words = self.count_words(
                optimized
            )

            if optimized_words > self.MAX_BATCH_WORDS:

                raise ValueError(
                    "Optimized batch exceeds word limit."
                )

            original_difference = abs(
                original_words - target_words
            )

            optimized_difference = abs(
                optimized_words - target_words
            )

            if optimized_difference >= original_difference:

                print(
                    "[Duration Optimizer] "
                    "No improvement. Preserving original."
                )

                return batch

            print(
                f"[Duration Optimizer] "
                f"{original_words} -> "
                f"{optimized_words} words"
            )

            return optimized

        except Exception as error:

            print(
                "[Duration Optimizer] Error:",
                error
            )

            print(
                "[Duration Optimizer] "
                "Preserving original batch."
            )

            return batch

    def run(self, script, duration):

        if type(duration) is not int or duration < 1:

            raise ValueError(
                "Duration must be a positive integer."
            )

        validated_script = (
            PodcastScript.model_validate(script)
            .model_dump()
        )

        current_dialogue = (
            validated_script["dialogue"]
        )

        initial_report = self.get_duration_report(
            current_dialogue,
            duration
        )

        print("\n--- INITIAL DURATION REPORT ---")

        print(
            json.dumps(
                initial_report,
                indent=4
            )
        )

        for attempt in range(self.MAX_PASSES):

            report = self.get_duration_report(
                current_dialogue,
                duration
            )

            if report["within_range"]:

                break

            print(
                f"\n[Duration Optimizer] "
                f"Pass {attempt + 1}"
            )

            ratio = (
                report["target_words"]
                / report["actual_words"]
            )

            batches = self.create_batches(
                current_dialogue
            )

            optimized_dialogue = []

            for index, batch in enumerate(
                batches,
                start=1
            ):

                batch_words = self.count_words(
                    batch
                )

                batch_target = round(
                    batch_words * ratio
                )

                optimized_batch = self.optimize_batch(
                    batch=batch,
                    target_words=batch_target,
                    batch_number=index
                )

                optimized_dialogue.extend(
                    optimized_batch
                )

            old_difference = abs(
                self.count_words(current_dialogue)
                - report["target_words"]
            )

            new_difference = abs(
                self.count_words(optimized_dialogue)
                - report["target_words"]
            )

            if new_difference >= old_difference:

                print(
                    "[Duration Optimizer] "
                    "No overall improvement."
                )

                break

            current_dialogue = optimized_dialogue

        final_script = PodcastScript.model_validate({
            "title": validated_script["title"],
            "dialogue": current_dialogue
        }).model_dump()

        final_report = self.get_duration_report(
            final_script["dialogue"],
            duration
        )

        print("\n--- FINAL DURATION REPORT ---")

        print(
            json.dumps(
                final_report,
                indent=4
            )
        )

        if final_report["within_range"]:

            print(
                "[Duration Optimizer] "
                "Target duration achieved."
            )

        else:

            print(
                "[Duration Optimizer] "
                "WARNING: Duration outside tolerance."
            )

        return {
            "script": final_script,
            "initial_report": initial_report,
            "final_report": final_report,
            "modified": (
                final_script != validated_script
            ),
            "requires_fact_check": (
                final_script != validated_script
            )
        }