from fastapi.testclient import TestClient
from unittest.mock import patch
from backend.main import app
from backend import config

client = TestClient(app)

endpoint = "/privacy/sanitize"
payload = {"text": "Contact demo@example.com"}

assert config.INTERNAL_API_KEY, "API key missing"

# Test 1: Missing API key
response = client.post(endpoint, json=payload)
assert response.status_code == 401
print("PASS: Missing API key rejected")

# Test 2: Invalid API key
response = client.post(
    endpoint,
    json=payload,
    headers={"x-api-key": "invalid-test-key"}
)
assert response.status_code == 401
print("PASS: Invalid API key rejected")

# Test 3: Valid API key
response = client.post(
    endpoint,
    json=payload,
    headers={"x-api-key": config.INTERNAL_API_KEY}
)
assert response.status_code == 200
assert response.json()["text"] == "Contact [EMAIL REDACTED]"
print("PASS: Valid API key accepted")

# Test 4: Server key not configured
with patch.object(config, "INTERNAL_API_KEY", ""):
    response = client.post(endpoint, json=payload)
    assert response.status_code == 503
    print("PASS: Missing server configuration blocked")

print("\nAll 4 authentication tests passed.")
