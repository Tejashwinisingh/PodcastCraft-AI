
from services.face_detection_service import FaceDetectionService


def test_face_detection():

    service = FaceDetectionService()

    for speaker in ["alex", "sarah"]:

        print(f"\nDetecting {speaker.title()}...")

        result = service.detect_face(
            f"assets/avatars/{speaker}.png"
        )

        print(result)

        assert result["status"] == "COMPLETED", (
            f"{speaker.title()} face detection failed"
        )

    print("\nFace Detection Test: PASSED")


if __name__ == "__main__":
    test_face_detection()

