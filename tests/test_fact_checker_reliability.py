import json
from unittest.mock import Mock

from agents.fact_checker import FactCheckerAgent


SOURCE = "The hostel requested two geysers."

VALID = [
    {"speaker": "Alex", "text": "The hostel requested two geysers."},
    {"speaker": "Sarah", "text": "That is the request."}
]

INVALID = [
    {"speaker": "Alex", "text": "The hostel requested ten geysers."},
    {"speaker": "Sarah", "text": "That is the request."}
]


def make_response(approved, issues, dialogue):
    corrections = []

    if not approved:
        for entry_id, entry in enumerate(dialogue):
            if entry["text"] != INVALID[entry_id]["text"]:
                corrections.append({
                    "entry_id": entry_id,
                    "corrected_text": entry["text"],
                })

    return json.dumps({
        "approved": approved,
        "issues": issues,
        "corrections": corrections
    })


def make_agent():
    agent = FactCheckerAgent()
    agent.llm = Mock()
    agent.final_verifier = Mock()
    agent.final_verifier.verify.return_value = {
        "approved": True,
        "issues": [],
    }
    agent.RETRY_BACKOFF_SECONDS = 0
    return agent


def verify(agent, dialogue, source=SOURCE):
    return agent.verify_batch(
        batch=dialogue,
        source_text=source,
        batch_number=1,
        total_batches=1
    )


def test_valid_claim_approved():
    agent = make_agent()

    agent.llm.generate.return_value = make_response(
        True, [], VALID
    )

    result = verify(agent, VALID)

    assert result["approved"] is True
    assert result["dialogue"] == VALID


def test_missing_evidence_blocks_approval():
    agent = make_agent()

    result = verify(agent, VALID, "")

    assert result["approved"] is False
    agent.llm.generate.assert_not_called()


def test_unsupported_claim_rejected():
    agent = make_agent()

    agent.llm.generate.return_value = make_response(
        False, ["Unsupported geyser count"], INVALID
    )

    result = verify(agent, INVALID)

    assert result["approved"] is False
    assert result["issues"]


def test_correction_requires_reverification():
    agent = make_agent()

    agent.llm.generate.side_effect = [
        make_response(False, ["Incorrect count"], VALID),
        make_response(True, [], VALID)
    ]

    result = verify(agent, INVALID)

    assert result["approved"] is True
    assert result["dialogue"] == VALID
    assert agent.llm.generate.call_count == 2


def test_approved_response_with_correction_is_rejected():
    agent = make_agent()

    agent.llm.generate.return_value = json.dumps({
        "approved": True,
        "issues": [],
        "corrections": [{
            "entry_id": 0,
            "corrected_text": "A changed sentence.",
        }],
    })

    result = verify(agent, VALID)

    assert result["approved"] is False
    assert result["dialogue"] == VALID


def test_correction_cannot_change_speaker_assignment():
    agent = make_agent()
    agent.MAX_RETRIES = 1

    agent.llm.generate.return_value = make_response(
        False, ["Correction needed"], [
            {"speaker": "Sarah", "text": INVALID[0]["text"]},
            {"speaker": "Alex", "text": INVALID[1]["text"]},
        ]
    )

    result = verify(agent, INVALID)

    assert result["approved"] is False
    assert [entry["speaker"] for entry in result["dialogue"]] == [
        "Alex", "Sarah"
    ]


def test_invalid_json_rejected():
    agent = make_agent()
    agent.llm.generate.return_value = "Invalid JSON"

    result = verify(agent, VALID)

    assert result["approved"] is False
    assert agent.llm.generate.call_count == agent.MAX_RETRIES


def test_llm_failure_blocks_approval():
    agent = make_agent()

    agent.llm.generate.side_effect = RuntimeError(
        "Ollama unavailable"
    )

    result = verify(agent, VALID)

    assert result["approved"] is False


def test_unverified_correction_not_approved():
    agent = make_agent()
    agent.MAX_RETRIES = 1

    agent.llm.generate.return_value = make_response(
        False, ["Incorrect count"], VALID
    )

    result = verify(agent, INVALID)

    assert result["approved"] is False


def test_batch_keeps_long_dialogue_entries_intact():
    agent = make_agent()

    batches = agent.create_batches([
        {"speaker": "Alex", "text": "word " * 600}
    ])

    assert len(batches) == 1
    assert batches[0][0]["text"] == "word " * 600
