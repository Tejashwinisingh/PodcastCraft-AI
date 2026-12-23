class VoiceConfigService:

    DEFAULT_MODE = "dual"

    MODES = {
        "male": {
            "name": "Alex",
            "label": "Alex - Male Narrator",
            "speakers": ["Alex"]
        },
        "female": {
            "name": "Sarah",
            "label": "Sarah - Female Narrator",
            "speakers": ["Sarah"]
        },
        "dual": {
            "name": "Alex & Sarah",
            "label": "Alex & Sarah - Dual Host",
            "speakers": ["Alex", "Sarah"]
        }
    }

    @classmethod
    def normalize(cls, mode):

        if not isinstance(mode, str):
            raise ValueError("Voice mode must be a string.")

        mode = mode.strip().lower()

        if mode not in cls.MODES:
            raise ValueError("Unsupported voice mode.")

        return mode

    @classmethod
    def get_speakers(cls, mode):

        mode = cls.normalize(mode)

        return list(cls.MODES[mode]["speakers"])

    @classmethod
    def get_modes(cls):

        return [
            {
                "mode": mode,
                "name": config["name"],
                "label": config["label"],
                "speakers": list(config["speakers"])
            }
            for mode, config in cls.MODES.items()
        ]

    @classmethod
    def get_prompt_instruction(cls, mode):

        mode = cls.normalize(mode)

        if mode == "male":
            return (
                "Generate a single-host educational narration. "
                "Alex is the only narrator. "
                "Every dialogue entry must use speaker Alex. "
                "Do not include Sarah or another speaker. "
                "Use natural, connected explanations."
            )

        if mode == "female":
            return (
                "Generate a single-host educational narration. "
                "Sarah is the only narrator. "
                "Every dialogue entry must use speaker Sarah. "
                "Do not include Alex or another speaker. "
                "Use natural, connected explanations."
            )

        return (
            "Generate a natural conversation between Alex and Sarah. "
            "Both hosts must participate. "
            "Alex asks meaningful questions. "
            "Sarah explains the concepts."
        )

    @classmethod
    def validate_speakers(cls, dialogue, mode):

        expected = set(cls.get_speakers(mode))

        actual = {
            line["speaker"]
            if isinstance(line, dict)
            else line.speaker
            for line in dialogue
        }

        if actual != expected:
            raise ValueError(
                f"Invalid speakers for voice mode {mode}. "
                f"Expected {sorted(expected)}, "
                f"received {sorted(actual)}."
            )

        return True
