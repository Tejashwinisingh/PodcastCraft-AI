import cv2
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "outputs/shared_studio"

image = cv2.imread(str(OUTPUT / "test_frame.png"))

if image is None:
    raise RuntimeError("Test frame not found")

gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
gray = cv2.equalizeHist(gray)

frontal = cv2.CascadeClassifier(
    cv2.data.haarcascades +
    "haarcascade_frontalface_default.xml"
)

profile = cv2.CascadeClassifier(
    cv2.data.haarcascades +
    "haarcascade_profileface.xml"
)

faces = []

for detector in (frontal, profile):
    detected = detector.detectMultiScale(
        gray,
        scaleFactor=1.1,
        minNeighbors=5,
        minSize=(40, 40)
    )

    faces.extend([list(map(int, box)) for box in detected])

flipped = cv2.flip(gray, 1)

for x, y, w, h in profile.detectMultiScale(
    flipped,
    scaleFactor=1.1,
    minNeighbors=5,
    minSize=(40, 40)
):
    faces.append([
        image.shape[1] - int(x) - int(w),
        int(y), int(w), int(h)
    ])

selected = []

if faces:
    indices = cv2.dnn.NMSBoxes(
        faces,
        [1.0] * len(faces),
        0.5,
        0.3
    )

    selected = [
        faces[int(i)]
        for i in indices.flatten()
    ] if len(indices) else []

selected.sort(key=lambda box: box[0])

results = []

for index, (x, y, w, h) in enumerate(selected):
    label = f"Face {index + 1}"

    cv2.rectangle(
        image, (x, y), (x+w, y+h),
        (0, 255, 0), 2
    )

    cv2.putText(
        image, label,
        (x, max(20, y-10)),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.7, (0, 255, 0), 2
    )

    results.append({
        "face_id": index + 1,
        "bbox": [x, y, x+w, y+h]
    })

cv2.imwrite(
    str(OUTPUT / "detected_faces.png"),
    image
)

with open(OUTPUT / "faces.json", "w") as file:
    json.dump(results, file, indent=4)

print("Total faces detected:", len(results))
print(json.dumps(results, indent=4))

if len(results) == 2:
    print("Dual-face detection candidate: SUCCESS")
else:
    print("REVIEW REQUIRED: Expected exactly two faces")
