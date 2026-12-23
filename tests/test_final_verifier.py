import pytest
import requests

from backend.config import OLLAMA_BASE_URL, VERIFICATION_MODEL
from services.final_verifier import FinalVerifier


SOURCE = """
The college digital library was established in 2020.
It contains 500 books and 20 computers.
Students can borrow a maximum of 3 books for 14 days.
It has a seating capacity of 60 students.
"""


@pytest.fixture(scope="module", autouse=True)
def require_local_verifier_model():
    try:
        response = requests.get(
            f"{OLLAMA_BASE_URL.rstrip('/')}/api/tags",
            timeout=2,
        )
        response.raise_for_status()
        models = {
            item.get("name", "").split(":")[0]
            for item in response.json().get("models", [])
        }
    except (requests.RequestException, ValueError):
        pytest.skip("Local Ollama is unavailable; live verifier test skipped.")

    if VERIFICATION_MODEL.split(":")[0] not in models:
        pytest.skip(
            f"Configured local verifier model {VERIFICATION_MODEL} is not installed."
        )


@pytest.mark.parametrize(
    "text,expected",
    [
        (
            "The library contains 500 books and 20 computers.",
            True
        ),
        (
            "The library contains a total of 500 items, "
            "including 500 books and 20 computers.",
            False
        ),
        (
            "The new library is significantly larger "
            "than the previous library.",
            False
        ),
        (
            "Previously students could borrow only one book.",
            False
        ),
        (
            "Students can borrow three books for fourteen days.",
            True
        )
    ]
)
def test_final_verification(text, expected):

    verifier = FinalVerifier()

    result = verifier.verify(
        dialogue=[
            {"speaker": "Alex", "text": text}
        ],
        evidence=SOURCE
    )

    print("\nClaim:", text)
    print("Expected:", expected)
    print("Result:", result)

    assert result["approved"] is expected
