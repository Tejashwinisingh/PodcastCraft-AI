from fastapi import HTTPException
from backend.main import run_agent

SENSITIVE = "privacy-test@example.com"

def test_error(error, expected_status):
    def work():
        raise error

    try:
        run_agent("Document Reader", "test-id", work)

    except HTTPException as response:
        assert response.status_code == expected_status
        assert SENSITIVE not in str(response.detail)

        print(f"PASS: {type(error).__name__} protected")
        return

    raise AssertionError("Expected HTTPException")


test_error(ValueError(SENSITIVE), 422)
test_error(FileNotFoundError(SENSITIVE), 422)
test_error(RuntimeError(SENSITIVE), 500)
test_error(FileExistsError(SENSITIVE), 409)

result = run_agent(
    "Document Reader",
    "test-id",
    lambda: {"total_pages": 1}
)

assert result["status"] == "COMPLETED"
assert result["total_pages"] == 1

print("PASS: Successful agent response")
print("\nAll 5 safe agent error tests passed.")
