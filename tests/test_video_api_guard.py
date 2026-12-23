"""Guard rails for the studio video queue. No render and no database write."""
from uuid import uuid4

from fastapi import HTTPException

from backend.animated_video_api import generate_animated_video


def expect_status(status, **kwargs):
    try:
        generate_animated_video(uuid4(), **kwargs)
    except HTTPException as error:
        assert error.status_code == status, error.detail
        return
    raise AssertionError(f"Expected HTTP {status}")


if __name__ == "__main__":
    expect_status(400, studio_mode="cinema")
    print("PASS invalid studio mode")
    expect_status(400, studio_mode="classroom", grade="college")
    print("PASS unsupported grade")
    expect_status(400, studio_mode="classroom", grade=None)
    print("PASS missing classroom grade")
    print("ALL VIDEO API GUARDS PASSED")
