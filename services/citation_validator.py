import re


class CitationValidator:

    PAGE_PATTERN = re.compile(
        r"\b(?:pages?|pp?\.?)\s*(\d+)"
        r"(?:\s*[-–]\s*(\d+))?\b",
        re.IGNORECASE
    )

    def validate(self, dialogue, allowed_pages):

        issues = []
        allowed_pages = set(allowed_pages)

        for index, entry in enumerate(dialogue, start=1):

            for match in self.PAGE_PATTERN.finditer(
                entry["text"]
            ):

                start = int(match.group(1))
                end = int(match.group(2) or start)

                if (
                    start < 1
                    or end < start
                    or end - start + 1 > len(allowed_pages)
                    or any(
                        page not in allowed_pages
                        for page in range(start, end + 1)
                    )
                ):

                    issues.append(
                        f"Dialogue {index}: "
                        f"Unverified page reference "
                        f"'{match.group(0)}'."
                    )

        return {
            "approved": not issues,
            "issues": issues
        }
