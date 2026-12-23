
from pathlib import Path

import cv2


class FaceDetectionService:

    def __init__(self):

        cascade_path = (
            cv2.data.haarcascades
            + "haarcascade_frontalface_default.xml"
        )

        self.detector = cv2.CascadeClassifier(cascade_path)

        if self.detector.empty():
            raise RuntimeError("Face detector loading failed")

    def detect_face(self, image_path):

        image = cv2.imread(str(image_path))

        if image is None:
            raise ValueError(f"Cannot load {image_path}")

        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

        faces = self.detector.detectMultiScale(
            gray,
            scaleFactor=1.1,
            minNeighbors=4,
            minSize=(60, 60)
        )

        if len(faces) == 0:
            return {
                "status": "FAILED",
                "message": "No face detected"
            }

        x, y, w, h = map(
            int,
            max(faces, key=lambda face: face[2] * face[3])
        )

        preview = image.copy()

        cv2.rectangle(
            preview,
            (x, y),
            (x + w, y + h),
            (0, 255, 0),
            3
        )

        output_dir = Path("outputs/face_detection")
        output_dir.mkdir(parents=True, exist_ok=True)

        output_path = output_dir / Path(image_path).name

        if not cv2.imwrite(str(output_path), preview):
            raise RuntimeError("Preview saving failed")

        return {
            "status": "COMPLETED",
            "faces_detected": len(faces),
            "bounding_box": {
                "x": x,
                "y": y,
                "width": w,
                "height": h
            },
            "preview_path": str(output_path)
        }

