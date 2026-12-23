import json
from copy import deepcopy
from unittest.mock import Mock

from agents.fact_checker import FactCheckerAgent


SOURCE = "The library has 500 books and 20 computers."
SUPPORTED = [
    {"speaker": "Alex", "text": "The library contains 500 books."},
    {"speaker": "Sarah", "text": "There are 20 computers too."},
]


def model_response(approved, issues=None, corrections=None):
    return json.dumps({
        "approved": approved,
        "issues": issues or [],
        "corrections": corrections or [],
    })


def make_agent():
    agent = FactCheckerAgent()
    agent.llm = Mock()
    agent.final_verifier = Mock()
    agent.final_verifier.verify.return_value = {
        "approved": True,
        "issues": [],
    }
    return agent


def run(agent, dialogue):
    return agent.verify_batch(
        batch=dialogue,
        source_text=SOURCE,
        batch_number=1,
        total_batches=1,
    )


def test_supported_paraphrases_are_preserved():
    agent = make_agent()
    agent.llm.generate.return_value = model_response(True)

    result = run(agent, deepcopy(SUPPORTED))

    assert result["approved"] is True
    assert result["dialogue"] == SUPPORTED
    assert agent.llm.generate.call_count == 1


def test_repeated_verifier_objection_stops_without_rewriting():
    agent = make_agent()
    agent.llm.generate.return_value = model_response(True)
    agent.final_verifier.verify.side_effect = [
        {"approved": False, "issues": ["Unsupported computer count."]},
        {"approved": False, "issues": ["Unsupported computer count."]},
    ]

    result = run(agent, deepcopy(SUPPORTED))

    assert result["approved"] is False
    assert result["dialogue"] == SUPPORTED
    assert "Repeated independent-verifier rejection without a dialogue change; manual review is required." in result["issues"]
    assert agent.llm.generate.call_count == 2


def test_correction_cycle_stops_for_human_review():
    agent = make_agent()
    agent.llm.generate.side_effect = [
        model_response(
            False,
            ["Rephrase the supported book count."],
            [{"entry_id": 0, "corrected_text": "The library has 500 books."}],
        ),
        model_response(
            False,
            ["Restore the supported book count."],
            [{"entry_id": 0, "corrected_text": SUPPORTED[0]["text"]}],
        ),
    ]

    result = run(agent, deepcopy(SUPPORTED))

    assert result["approved"] is False
    assert result["dialogue"][0]["text"] == "The library has 500 books."
    assert "Correction cycle detected; manual review is required." in result["issues"]
    assert agent.llm.generate.call_count == 2
    agent.final_verifier.verify.assert_not_called()


def test_corrections_emit_real_progress_stage():
    agent = make_agent()
    original = deepcopy(SUPPORTED)
    original[0]["text"] = "The library contains 50 books."
    agent.llm.generate.side_effect = [
        model_response(
            False,
            ["The book count conflicts with the source."],
            [{
                "entry_id": 0,
                "corrected_text": SUPPORTED[0]["text"],
            }],
        ),
        model_response(True),
    ]
    events = []

    result = agent.verify_batch(
        batch=original,
        source_text=SOURCE,
        batch_number=1,
        total_batches=1,
        document_id="document-1",
        progress_callback=events.append,
    )

    assert result["approved"] is True
    assert result["dialogue"] == SUPPORTED
    assert events == [{
        "document_id": "document-1",
        "stage": "SCRIPT_CORRECTION",
        "message": "Correcting script",
    }]
