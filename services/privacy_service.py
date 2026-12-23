import re

from loguru import logger


class PrivacyService:

    PATTERNS = {
        "email": (
            re.compile(
                r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
            ),
            "[EMAIL REDACTED]"
        ),

        "phone": (
            re.compile(
                r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)"
            ),
            "[PHONE REDACTED]"
        ),

        "aadhaar": (
            re.compile(
                r"(?<!\d)[2-9]\d{3}[\s-]\d{4}[\s-]\d{4}(?!\d)"
            ),
            "[ID REDACTED]"
        ),

        "pan": (
            re.compile(
                r"\b[A-Z]{5}[0-9]{4}[A-Z]\b",
                re.IGNORECASE
            ),
            "[PAN REDACTED]"
        )
    }

    def sanitize_text(self, text):

        if not isinstance(text, str):
            raise TypeError("Expected text as a string")

        counts = {}

        for category, (pattern, replacement) in self.PATTERNS.items():

            text, count = pattern.subn(
                replacement,
                text
            )

            counts[category] = count

        return {
            "text": text,
            "redactions": counts,
            "total_redactions": sum(counts.values())
        }

    def contains_sensitive_data(self, text):

        return any(
            pattern.search(text)
            for pattern, _ in self.PATTERNS.values()
        )

    def run(self, text):

        result = self.sanitize_text(text)

        logger.info(
            "[Privacy Service] Redacted {} sensitive values",
            result["total_redactions"]
        )

        return result
