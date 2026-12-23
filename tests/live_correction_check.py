import os
import requests

from dotenv import load_dotenv
from services.script_approval_service import (
    ScriptApprovalService
)

load_dotenv(".env")

BASE = "http://172.17.0.1:8001"

HEADERS = {
    "x-api-key": os.environ["INTERNAL_API_KEY"]
}

document = """
Java is an object-oriented programming language.
Java supports encapsulation, inheritance,
polymorphism and abstraction.
Java programs compile into bytecode and execute
on the Java Virtual Machine.
Java provides automatic memory management
through garbage collection.
"""

response = requests.post(
    BASE + "/documents/register",
    headers=HEADERS,
    files={
        "file": (
            "java_correction_test.txt",
            document.encode(),
            "text/plain"
        )
    },
    timeout=30
)

response.raise_for_status()

document_id = response.json()["document_id"]

print("PASS: Document registered")

original_script = {
    "title": "Java Programming",
    "dialogue": [
        {
            "speaker": "Alex",
            "text": "Java does not support encapsulation."
        },
        {
            "speaker": "Sarah",
            "text": "Java programs execute on the Java Virtual Machine."
        }
    ]
}

response = requests.post(
    BASE + "/agents/fact-checker",
    headers=HEADERS,
    json={
        "document_id": document_id,
        "script": original_script,
        "attempt": 1
    },
    timeout=120
)

response.raise_for_status()

result = response.json()

print("Fact Checker decision:", result["decision"])

assert not ScriptApprovalService.is_approved(
    document_id,
    original_script
), "SECURITY FAILURE: Incorrect script approved"

print("PASS: Incorrect script not approved")

response = requests.post(
    BASE + "/agents/voice",
    headers=HEADERS,
    json={
        "document_id": document_id,
        "script": original_script,
        "duration": 1,
        "approval_method": "FACT_CHECK"
    },
    timeout=30
)

assert response.status_code == 403

print("PASS: Incorrect script blocked by Voice API")

if result["decision"] == "APPROVED":

    corrected = result["corrected_script"]

    original_hash = ScriptApprovalService.hash_script(
        original_script
    )

    corrected_hash = ScriptApprovalService.hash_script(
        corrected
    )

    assert original_hash != corrected_hash

    assert ScriptApprovalService.is_approved(
        document_id,
        corrected
    )

    print("PASS: Corrected script hash differs")
    print("PASS: Corrected script approval recorded")

    print("\nCorrected dialogue:")

    for entry in corrected["dialogue"]:
        print(entry["speaker"] + ":", entry["text"])

    print("\nCORRECTION REGRESSION CHECKS PASSED")

else:

    print("PASS: Fact Checker failed closed")
    print("Issues:", result["issues"])
    print("Correction approval scenario not exercised.")

