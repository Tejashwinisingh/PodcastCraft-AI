from fastapi.testclient import TestClient
from backend.main import app
from backend import config

client = TestClient(app)

headers = {}

if config.INTERNAL_API_KEY:
    headers["x-api-key"] = config.INTERNAL_API_KEY

cases = [
    ("Email", "Contact demo@example.com", "[EMAIL REDACTED]"),
    ("Phone", "Call +91-9876543210", "[PHONE REDACTED]"),
    ("Aadhaar", "ID 2345 6789 0123", "[ID REDACTED]"),
    ("PAN", "PAN ABCDE1234F", "[PAN REDACTED]"),
    ("Safe text", "Create an educational podcast", "Create an educational podcast"),
]

for name, text, expected in cases:

    response = client.post(
        "/privacy/sanitize",
        json={"text": text},
        headers=headers
    )

    assert response.status_code == 200, name

    result = response.json()

    assert expected in result["text"], name
    assert result["status"] == "SANITIZED", name

    if name != "Safe text":
        assert text != result["text"], name
        assert result["total_redactions"] == 1, name
    else:
        assert result["total_redactions"] == 0, name

    print(f"PASS: {name}")

for name, payload in [
    ("Empty text", {"text": ""}),
    ("Whitespace", {"text": "   "}),
    ("Missing text", {}),
    ("Oversized text", {"text": "a" * (config.MAX_PROMPT_CHARS + 1)})
]:

    response = client.post(
        "/privacy/sanitize",
        json=payload,
        headers=headers
    )

    assert response.status_code == 422, name
    print(f"PASS: {name} rejected")

print("\nAll 9 functional tests passed.")
