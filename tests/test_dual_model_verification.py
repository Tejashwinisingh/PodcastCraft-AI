import json
from copy import deepcopy
from unittest.mock import Mock

import pytest

from agents.fact_checker import FactCheckerAgent


DIALOGUE = [
    {
        "speaker": "Alex",
        "text": "The library contains 500 books."
    },
    {
        "speaker": "Sarah",
        "text": "It contains 20 computers."
    }
]

SOURCE = (
    "The library contains 500 books and 20 computers."
)


def response(approved, issues=None, corrections=None):

    return json.dumps({
        "approved": approved,
        "issues": issues or [],
        "corrections": corrections or []
    })


@pytest.fixture
def agent():

    checker = FactCheckerAgent()

    checker.llm = Mock()
    checker.final_verifier = Mock()

    checker.llm.generate.return_value = response(True)
    checker.RETRY_BACKOFF_SECONDS = 0

    checker.final_verifier.verify.return_value = {
        "approved": True,
        "issues": []
    }

    return checker


def execute(agent):

    return agent.verify_batch(
        batch=deepcopy(DIALOGUE),
        source_text=SOURCE,
        batch_number=1,
        total_batches=1
    )


def test_both_models_approve(agent):

    result = execute(agent)

    assert result["approved"] is True
    assert result["issues"] == []

    agent.final_verifier.verify.assert_called_once_with(
        dialogue=DIALOGUE,
        evidence=SOURCE
    )


def test_primary_rejection_blocks_approval(agent):

    agent.llm.generate.return_value = response(
        False,
        ["Unsupported claim"]
    )

    result = execute(agent)

    assert result["approved"] is False

    agent.final_verifier.verify.assert_not_called()


def test_final_verifier_rejection(agent):

    agent.MAX_RETRIES = 1

    agent.final_verifier.verify.return_value = {
        "approved": False,
        "issues": ["Unsupported numerical claim"]
    }

    result = execute(agent)

    assert result["approved"] is False
    assert result["issues"]


def test_final_verifier_inconsistent_approval(agent):

    agent.MAX_RETRIES = 1

    agent.final_verifier.verify.return_value = {
        "approved": True,
        "issues": ["Unresolved factual error"]
    }

    result = execute(agent)

    assert result["approved"] is False


def test_final_verifier_failure(agent):

    agent.final_verifier.verify.side_effect = (
        RuntimeError("Verifier unavailable")
    )

    result = execute(agent)

    assert result["approved"] is False

    assert agent.llm.generate.call_count == agent.MAX_RETRIES


def test_correction_and_reverification(agent):

    corrected = deepcopy(DIALOGUE)

    corrected[0]["text"] = (
        "There are 500 books in the library."
    )

    agent.llm.generate.side_effect = [
        response(True),
        response(
            False,
            ["Correction requested"],
            [{
                "entry_id": 0,
                "corrected_text": corrected[0]["text"],
            }]
        ),
        response(True)
    ]

    agent.final_verifier.verify.side_effect = [
        {
            "approved": False,
            "issues": ["Rewrite requested"]
        },
        {
            "approved": True,
            "issues": []
        }
    ]

    result = execute(agent)

    assert result["approved"] is True
    assert result["dialogue"] == corrected

    assert agent.final_verifier.verify.call_count == 2


def test_missing_evidence_blocks_both_models(agent):

    result = agent.verify_batch(
        batch=deepcopy(DIALOGUE),
        source_text="",
        batch_number=1,
        total_batches=1
    )

    assert result["approved"] is False

    agent.llm.generate.assert_not_called()
    agent.final_verifier.verify.assert_not_called()


def test_retry_limit_blocks_unverified_correction(agent):

    agent.MAX_RETRIES = 1

    corrected = deepcopy(DIALOGUE)
    corrected[0]["text"] = "There are 500 books."

    agent.llm.generate.return_value = response(
        False,
        ["Correction required"],
        [{
            "entry_id": 0,
            "corrected_text": corrected[0]["text"],
        }]
    )

    result = execute(agent)

    assert result["approved"] is False

    agent.final_verifier.verify.assert_not_called()

