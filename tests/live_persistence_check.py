import os
import sqlite3
import requests
import hashlib

from contextlib import closing
from dotenv import load_dotenv
from services.script_approval_service import ScriptApprovalService

load_dotenv(".env")

BASE = "http://172.17.0.1:8001"

HEADERS = {
    "x-api-key": os.environ["INTERNAL_API_KEY"]
}

document = """
Java is an object-oriented programming language.
Java programs compile into bytecode and execute
on the Java Virtual Machine.
Java supports encapsulation, inheritance,
polymorphism and abstraction.
Java provides automatic memory management
through garbage collection.
These features help developers build reusable
software applications.
"""

response = requests.post(
    BASE + "/documents/register",
    headers=HEADERS,
    files={
        "file": (
            "java_live_test.txt",
            document.encode(),
            "text/plain"
        )
    },
    timeout=30
)

response.raise_for_status()
document_id = response.json()["document_id"]

print("PASS: Document registered")
print("Document ID:", document_id)

script = {
    "title": "Java Programming Essentials",
    "dialogue": [
        {
            "speaker": "Alex",
            "text": "Java is an object-oriented programming language."
        },
        {
            "speaker": "Sarah",
            "text": "Java programs compile into bytecode and execute on the Java Virtual Machine."
        },
        {
            "speaker": "Alex",
            "text": "Java supports encapsulation, inheritance, polymorphism and abstraction."
        },
        {
            "speaker": "Sarah",
            "text": "Java provides automatic memory management through garbage collection."
        }
    ]
}

response = requests.post(
    BASE + "/agents/fact-checker",
    headers=HEADERS,
    json={
        "document_id": document_id,
        "script": script,
        "attempt": 1
    },
    timeout=120
)

response.raise_for_status()
verification = response.json()

print("Fact Checker:", verification["decision"])

assert verification["decision"] == "APPROVED", verification

verified_script = verification["corrected_script"]

assert ScriptApprovalService.is_approved(
    document_id, verified_script
)

print("PASS: Script approval verified")

payload = {
    "document_id": document_id,
    "script": verified_script,
    "duration": 1,
    "approval_method": "FACT_CHECK"
}

modified = {
    **payload,
    "script": {
        **verified_script,
        "title": "Unauthorized Modified Script"
    }
}

response = requests.post(
    BASE + "/agents/voice",
    headers=HEADERS,
    json=modified,
    timeout=30
)

assert response.status_code == 403
print("PASS: Modified script rejected")

print("Generating real audio...", flush=True)

response = requests.post(
    BASE + "/agents/voice",
    headers=HEADERS,
    json=payload,
    timeout=300
)

print("Voice HTTP:", response.status_code)

response.raise_for_status()
result = response.json()

assert result["status"] == "COMPLETED"
assert result["persisted"] is True

podcast_id = result["podcast_id"]

print("PASS: Audio generated and persisted")

with closing(sqlite3.connect(
    "data/podcastcraft.db"
)) as conn:

    podcast = conn.execute("""
        SELECT title, status
        FROM podcasts
        WHERE id = ?
    """, (podcast_id,)).fetchone()

    assert podcast is not None
    assert podcast[1] == "COMPLETED"

    print("PASS: Podcast metadata stored")

    media = conn.execute("""
        SELECT file_size, media_data
        FROM podcast_media
        WHERE podcast_id = ?
        AND media_type = 'audio'
    """, (podcast_id,)).fetchone()

    assert media is not None
    assert media[0] == len(media[1])
    assert media[0] > 0

    print("PASS: Audio BLOB stored")
    print("Audio bytes:", media[0])

    expected_hash = hashlib.sha256(
        media[1]
    ).hexdigest()

    timeline = conn.execute("""
        SELECT sample_rate, total_samples
        FROM podcast_timelines
        WHERE podcast_id = ?
    """, (podcast_id,)).fetchone()

    assert timeline is not None
    assert timeline[0] == 24000
    assert timeline[1] > 0

    print("PASS: Speaker timeline stored")

response = requests.get(
    BASE + f"/audio/{podcast_id}",
    timeout=60
)

assert response.status_code == 200

assert hashlib.sha256(
    response.content
).hexdigest() == expected_hash

print("PASS: Audio streaming integrity")

response = requests.get(
    BASE + f"/audio/{podcast_id}",
    headers={"Range": "bytes=0-1023"},
    timeout=30
)

assert response.status_code == 206
assert len(response.content) == 1024

print("PASS: Partial audio streaming")

response = requests.get(
    BASE + f"/podcasts/{podcast_id}",
    timeout=30
)

response.raise_for_status()

print("PASS: Podcast details API")

print("\nPodcast ID:", podcast_id)
print("Audio URL:", BASE + f"/audio/{podcast_id}")
print("\nALL LIVE PERSISTENCE CHECKS PASSED")
