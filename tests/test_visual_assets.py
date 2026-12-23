from pathlib import Path
from PIL import Image

assets = [
    ("assets/characters/kids/sarah.png", True),
    ("assets/characters/kids/alex.png", True),
    ("assets/environments/kids_classroom.png", False),
    ("assets/environments/professional_studio.png", False)
]

passed = 0

for filename, transparent in assets:

    path = Path(filename)

    if not path.is_file():
        print("PENDING:", filename)
        continue

    with Image.open(path) as img:

        if transparent:
            alpha = img.convert("RGBA").getchannel("A")

            if alpha.getextrema()[0] == 255:
                print("FAIL: No transparency:", filename)
                continue

        print(
            "PASS:", filename,
            "| Size:", img.size,
            "| Mode:", img.mode
        )

        passed += 1

print(f"\nAssets ready: {passed}/{len(assets)}")
