class LanguageService:

    LANGUAGES = {
        "en": "English"
    }

    DEFAULT_LANGUAGE = "en"

    @classmethod
    def normalize(cls, language: str) -> str:

        if not isinstance(language, str):
            raise ValueError("Language must be a string.")

        if language.strip().lower() in ("en", "english"):
            return "en"

        raise ValueError("Only English is supported.")

    @classmethod
    def get_language_name(cls, language: str) -> str:
        cls.normalize(language)
        return "English"

    @classmethod
    def get_languages(cls) -> list:
        return [{"code": "en", "name": "English"}]

    @classmethod
    def get_prompt_instruction(cls, language: str) -> str:

        cls.normalize(language)

        return (
            "Generate all spoken content in natural English. "
            "Preserve factual accuracy and technical meaning. "
            "Keep JSON keys and speaker identifiers unchanged. "
            "Do not modify source citations or identifiers."
        )
