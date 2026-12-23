import cv2
import json
import numpy as np
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "outputs/shared_studio"

with open(OUTPUT / "faces.json") as f:
    faces = json.load(f)

if len(faces) != 2:
    raise RuntimeError("Exactly two faces required")

cap = cv2.VideoCapture(
    str(OUTPUT / "studio_input.mp4")
)

fps = cap.get(cv2.CAP_PROP_FPS)
width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

# Detection was performed at 2 seconds.
start_frame = round(2 * fps)
cap.set(cv2.CAP_PROP_POS_FRAMES, start_frame)

ret, frame = cap.read()

if not ret:
    raise RuntimeError("Cannot read reference frame")

previous_gray = cv2.cvtColor(
    frame, cv2.COLOR_BGR2GRAY
)

boxes = [
    np.array(face["bbox"], dtype=float)
    for face in faces
]

writer = cv2.VideoWriter(
    str(OUTPUT / "tracked_studio.mp4"),
    cv2.VideoWriter_fourcc(*"mp4v"),
    fps,
    (width, height)
)

if not writer.isOpened():
    raise RuntimeError("Cannot create output video")

def get_points(gray, box):
    x1, y1, x2, y2 = map(int, box)
    mask = np.zeros(gray.shape, dtype=np.uint8)
    mask[y1:y2, x1:x2] = 255

    return cv2.goodFeaturesToTrack(
        gray,
        maxCorners=80,
        qualityLevel=0.01,
        minDistance=4,
        mask=mask
    )

timeline = []
frame_id = start_frame

while True:
    gray = cv2.cvtColor(
        frame, cv2.COLOR_BGR2GRAY
    )

    records = []

    for i, box in enumerate(boxes):
        valid = True

        if frame_id > start_frame:
            points = get_points(previous_gray, box)

            valid = points is not None and len(points) >= 5

            if valid:
                new_points, status, error = (
                    cv2.calcOpticalFlowPyrLK(
                        previous_gray, gray,
                        points, None
                    )
                )

                valid = (
                    new_points is not None
                    and status is not None
                )

                if valid:
                    good = status.ravel() == 1
                    valid = int(good.sum()) >= 5

                    if valid:
                        movement = np.median(
                            new_points[good] - points[good],
                            axis=0
                        ).reshape(2)

                        dx, dy = movement

                        box += [dx, dy, dx, dy]

                        box[[0, 2]] = np.clip(
                            box[[0, 2]], 0, width-1
                        )
                        box[[1, 3]] = np.clip(
                            box[[1, 3]], 0, height-1
                        )

        x1, y1, x2, y2 = map(int, box)

        color = (
            (0, 255, 0) if i == 0
            else (255, 150, 0)
        )

        if not valid:
            color = (0, 0, 255)

        label = f"Host {i+1}"
        if not valid:
            label += " - LOST"

        cv2.rectangle(
            frame, (x1, y1), (x2, y2),
            color, 2
        )

        cv2.putText(
            frame, label,
            (x1, max(20, y1-10)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7, color, 2
        )

        records.append({
            "host_id": i+1,
            "bbox": [x1, y1, x2, y2],
            "tracking_valid": bool(valid)
        })

    timeline.append({
        "frame": frame_id,
        "time": round(frame_id / fps, 3),
        "hosts": records
    })

    writer.write(frame)
    previous_gray = gray

    ret, frame = cap.read()

    if not ret:
        break

    frame_id += 1

cap.release()
writer.release()

with open(OUTPUT / "face_tracks.json", "w") as f:
    json.dump(timeline, f, indent=4)

failed = sum(
    not host["tracking_valid"]
    for entry in timeline
    for host in entry["hosts"]
)

print("Tracking completed")
print("Frames processed:", len(timeline))
print("Hosts:", len(boxes))
print("Invalid tracking observations:", failed)
print("Output:", OUTPUT / "tracked_studio.mp4")
