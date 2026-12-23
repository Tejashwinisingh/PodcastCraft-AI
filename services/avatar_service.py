
from pathlib import Path

from PIL import Image


class AvatarService:

    def __init__(self):
        self.studio_path = Path(
            "assets/studio/podcast_studio.webp"
        )

        self.avatar_dir = Path("assets/avatars")
        self.avatar_dir.mkdir(parents=True, exist_ok=True)

    def prepare_avatars(self):

        if not self.studio_path.exists():
            raise FileNotFoundError(
                "Podcast studio image not found"
            )

        with Image.open(self.studio_path) as source:
            image = source.convert("RGB")

        width, height = image.size
        midpoint = width // 2

        # Extract Alex from the left side
        alex = image.crop(
            (0, 0, midpoint, height)
        )

        # Extract Sarah from the right side
        sarah = image.crop(
            (midpoint, 0, width, height)
        )

        alex_path = self.avatar_dir / "alex.png"
        sarah_path = self.avatar_dir / "sarah.png"

        alex.save(alex_path)
        sarah.save(sarah_path)

        print("Avatar preparation successful")
        print("Alex:", alex_path)
        print("Sarah:", sarah_path)

        return {
            "status": "COMPLETED",
            "alex_path": str(alex_path),
            "sarah_path": str(sarah_path),
            "studio_width": width,
            "studio_height": height
        }

