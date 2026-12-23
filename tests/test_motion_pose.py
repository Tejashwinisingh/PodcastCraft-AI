"""Mouth and pose checks for the classroom illustrations."""
from PIL import Image
import numpy as np

from services.character_animation_service import animate_character


def _load():
    image = Image.open("assets/characters/kids/alex.png").convert("RGBA")
    bounds = image.getbbox()
    if bounds:
        image = image.crop(bounds)
    image.thumbnail((290, 440))
    return image


def _delta(left, right):
    a = np.asarray(left.convert("RGBA"), dtype=np.int16)
    b = np.asarray(right.convert("RGBA"), dtype=np.int16)
    height = min(a.shape[0], b.shape[0])
    width = min(a.shape[1], b.shape[1])
    return float(np.mean(np.abs(a[:height, :width] - b[:height, :width])))


def test_speaking_mouth_changes_with_pose():
    image = _load()
    opened = animate_character(image, "alex", True, (1.85, 0.92), 0.2)
    closed = animate_character(image, "alex", True, (0.12, 0.95), 0.2)
    assert _delta(opened, closed) > 0.4


def test_listener_ignores_the_speaker_mouth_pose():
    image = _load()
    heard_open = animate_character(image, "alex", False, (1.85, 0.92), 1.2)
    heard_closed = animate_character(image, "alex", False, (0.12, 0.95), 1.2)
    speaking_open = animate_character(image, "alex", True, (1.85, 0.92), 0.2)
    speaking_closed = animate_character(image, "alex", True, (0.12, 0.95), 0.2)
    assert _delta(heard_open, heard_closed) < _delta(speaking_open, speaking_closed)


def test_gesture_is_not_continuous():
    image = _load()
    peak = animate_character(image, "alex", True, (1.7, 0.9), 0.12)
    held = animate_character(image, "alex", True, (1.7, 0.9), 1.35)
    resting = animate_character(image, "alex", False, 0.0, 1.35)
    # After the gesture window the speaking pose settles near the listener.
    assert _delta(held, resting) < _delta(peak, resting)


if __name__ == "__main__":
    test_speaking_mouth_changes_with_pose()
    print("PASS mouth")
    test_listener_ignores_the_speaker_mouth_pose()
    print("PASS listener")
    test_gesture_is_not_continuous()
    print("PASS gesture hold")
    print("ALL MOTION TESTS PASSED")
