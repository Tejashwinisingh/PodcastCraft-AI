
from pathlib import Path

from PIL import Image
from services.avatar_service import AvatarService


def test_avatar_service():

    service = AvatarService()
    result = service.prepare_avatars()

    assert result["status"] == "COMPLETED"

    for speaker in ["alex", "sarah"]:

        path = Path(result[f"{speaker}_path"])

        assert path.exists()

        with Image.open(path) as image:
            print(f"{speaker.title()} resolution:", image.size)

            assert image.width > 0
            assert image.height > 0

    print("Avatar Service Test: PASSED")


if __name__ == "__main__":
    test_avatar_service()

