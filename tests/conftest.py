from unittest.mock import patch

import pytest


@pytest.fixture(autouse=True)
def mock_legacy_final_verifier(request):

    if request.node.path.name != "test_fact_checker_reliability.py":
        yield
        return

    with patch(
        "agents.fact_checker.FinalVerifier.verify",
        return_value={
            "approved": True,
            "issues": []
        }
    ):
        yield
