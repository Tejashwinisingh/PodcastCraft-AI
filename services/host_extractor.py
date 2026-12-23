import cv2
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "outputs/shared_studio"

with open(OUTPUT / "face_tracks.json") as f:
    tracks = json.load(f)

if not tracks:
    raise RuntimeError("Face tracks are empty")

if any(
    not host["tracking_valid"]
    for entry in tracks
    for host in entry["hosts"]
):
    raise RuntimeError("Invalid face tracks. Review tracking first.")

cap = cv2.VideoCapture(
    str(OUTPUT / "studio_input.mp4")
)

if not cap.isOpened():
    raise RuntimeError("Cannot open studio video")

fps = cap.get(cv2.CAP_PROP_FPS)
width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

# Fixed crop regions preserve spatial alignment.
regions = {}

for host_id in (1, 2):
    boxes = [
        host["bbox"]
        for entry in tracks
        for host in entry["hosts"]
        if host["host_id"] == host_id
    ]

    if not boxes:
        raise RuntimeError("Missing host track")

    x1 = min(b[0] for b in boxes)
    y1 = min(b[1] for b in boxes)
    x2 = max(b[2] for b in boxes)
    y2 = max(b[3] for b in boxes)

    padding = 60

    x1 = max(0, x1 - padding)
    y1 = max(0, y1 - padding)
    x2 = min(width, x2 + padding)
    y2 = min(height, y2 + padding)

    # Ensure even video dimensions.
    x2 -= (x2 - x1) % 2
    y2 -= (y2 - y1) % 2

    regions[host_id] = [x1, y1, x2, y2]

writers = {}

for host_id, box in regions.items():
    x1, y1, x2, y2 = box

    writers[host_id] = cv2.VideoWriter(
        str(OUTPUT / f"host_{host_id}.mp4"),
        cv2.VideoWriter_fourcc(*"mp4v"),
        fps,
        (x2-x1, y2-y1)
    )

    if not writers[host_id].isOpened():
        raise RuntimeError("Cannot create host video")

start_frame = tracks[0]["frame"]

cap.set(cv2.CAP_PROP_POS_FRAMES, start_frame)

processed = 0

try:
    for index, entry in enumerate(tracks):
        if entry["frame"] != start_frame + index:
            raise RuntimeError("Non-contiguous tracks")

        ret, frame = cap.read()

        if not ret:
            raise RuntimeError("Missing source frame")

        for host_id, box in regions.items():
            x1, y1, x2, y2 = box
            crop = frame[y1:y2, x1:x2]

            writers[host_id].write(crop)

        processed += 1

finally:
    cap.release()

    for writer in writers.values():
        writer.release()

metadata = {
    "fps": fps,
    "start_frame": start_frame,
    "total_frames": processed,
    "regions": regions
}

with open(OUTPUT / "crop_metadata.json", "w") as f:
    json.dump(metadata, f, indent=4)

print("Host extraction completed")
print("Frames processed:", processed)
print("Host 1:", OUTPUT / "host_1.mp4")
print("Host 2:", OUTPUT / "host_2.mp4")
print("Metadata:", OUTPUT / "crop_metadata.json")
