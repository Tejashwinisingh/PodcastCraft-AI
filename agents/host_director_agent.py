from pathlib import Path

from backend.schemas import PodcastScript


class HostDirectorAgent:

    ROOT = Path(__file__).resolve().parents[1]

    HOSTS = {
        "Alex": {
            "name": "Alex",
            "gender": "male",
            "avatar": "assets/avatars/alex.png",
            "voice": "am_michael"
        },
        "Sarah": {
            "name": "Sarah",
            "gender": "female",
            "avatar": "assets/avatars/sarah.png",
            "voice": "af_heart"
        }
    }

    def run(self, script, environment):

        validated = PodcastScript.model_validate(script)

        speakers = {
            item.speaker
            for item in validated.dialogue
        }

        if speakers == {"Alex"}:

            mode = "male"
            names = ["Alex"]

        elif speakers == {"Sarah"}:

            mode = "female"
            names = ["Sarah"]

        elif speakers == {"Alex", "Sarah"}:

            mode = "dual"
            names = ["Alex", "Sarah"]

        else:
            raise ValueError("Invalid speaker configuration")

        hosts = []

        for index, name in enumerate(names):

            host = dict(self.HOSTS[name])

            avatar = self.ROOT / host["avatar"]

            if not avatar.is_file():
                raise FileNotFoundError(
                    f"Missing avatar: {name}"
                )

            host["style"] = environment["host_style"]

            host["position"] = {
                "x": 180 if index == 0 else 1100,
                "y": 450
            }

            host["animations"] = {
                "speaking": True,
                "idle": True,
                "gestures": True,
                "active_highlight": True
            }

            hosts.append(host)

        return {
            "voice_mode": mode,
            "host_count": len(hosts),
            "hosts": hosts,
            "active_speaker": (
                validated.dialogue[0].speaker
            )
        }
