class DurationService:

    WORDS_PER_MINUTE = 130
    MAX_CHAPTER_MINUTES = 2

    def create_plan(self, duration: int):

        if type(duration) is not int or duration < 1:
            raise ValueError(
                "Duration must be a positive integer."
            )

        chapters = []
        remaining_minutes = duration
        chapter_number = 1

        while remaining_minutes > 0:

            chapter_minutes = min(
                remaining_minutes,
                self.MAX_CHAPTER_MINUTES
            )

            chapters.append({
                "chapter_number": chapter_number,
                "duration_minutes": chapter_minutes,
                "target_words": (
                    chapter_minutes * self.WORDS_PER_MINUTE
                )
            })

            remaining_minutes -= chapter_minutes
            chapter_number += 1

        return {
            "requested_duration": duration,
            "total_target_words": (
                duration * self.WORDS_PER_MINUTE
            ),
            "total_chapters": len(chapters),
            "chapters": chapters
        }