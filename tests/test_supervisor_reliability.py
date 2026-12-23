from copy import deepcopy
from threading import Lock
from unittest.mock import Mock, patch

import pytest

from agents.supervisor import SupervisorAgent


SCRIPT = {
    "title": "College Library",
    "dialogue": [
        {
            "speaker": "Alex",
            "text": "The library contains 500 books."
        },
        {
            "speaker": "Sarah",
            "text": "It opens at 9 AM."
        }
    ]
}

REPORT = {
    "actual_words": 130,
    "target_words": 130,
    "estimated_duration": 1,
    "within_range": True
}


@pytest.fixture
def pipeline():

    agent = SupervisorAgent.__new__(SupervisorAgent)

    tracker = Mock()

    components = [
        "document_reader",
        "chunking_service",
        "vector_service",
        "research_agent",
        "script_writer",
        "duration_optimizer",
        "fact_checker",
        "voice_agent",
        "audio_duration_service"
    ]

    for name in components:
        component = Mock()
        setattr(agent, name, component)
        tracker.attach_mock(component, name)

    agent.gpu_lock = Lock()
    agent._voice_lock = Lock()

    agent.document_reader.run.return_value = {
        "file_name": "library.pdf",
        "total_pages": 1,
        "full_text": (
            "The library contains 500 books. "
            "It opens at 9 AM."
        )
    }

    agent.chunking_service.create_chunks.return_value = [
        {"text": "The library contains 500 books."}
    ]

    agent.research_agent.run.return_value = {
        "research_notes": "Library information"
    }

    agent.script_writer.run.return_value = deepcopy(SCRIPT)

    agent.duration_optimizer.run.return_value = {
        "script": deepcopy(SCRIPT),
        "initial_report": REPORT,
        "final_report": REPORT,
        "modified": False
    }

    agent.duration_optimizer.get_duration_report.return_value = REPORT

    agent.fact_checker.run.return_value = {
        "approved": True,
        "issues": [],
        "corrected_script": deepcopy(SCRIPT)
    }

    agent.voice_agent.run.return_value = {
        "job_id": "test-audio",
        "total_segments": 2,
        "mp3_path": "outputs/test.mp3"
    }

    agent.audio_duration_service.validate_duration.return_value = {
        "within_range": True,
        "target_seconds": 60,
        "actual_seconds": 60,
        "duration_accuracy_percentage": 100
    }

    return agent, tracker


def execute(agent, duration=1, progress_callback=None):

    with patch("agents.supervisor.log_event"):
        return agent.run(
            file_path="library.pdf",
            user_prompt="Create a podcast",
            duration=duration,
            progress_callback=progress_callback
        )


def test_successful_pipeline(pipeline):

    agent, tracker = pipeline

    result = execute(agent)

    assert result["status"] == "COMPLETED"
    assert result["fact_check"]["approved"] is True

    agent.voice_agent.run.assert_called_once()
    assert agent.voice_agent.run.call_args.args == (SCRIPT,)
    assert agent.voice_agent.run.call_args.kwargs == {
        "job_id": result["document_id"],
        "overwrite": False,
    }


def test_agent_execution_order(pipeline):

    agent, tracker = pipeline

    result = execute(agent)

    assert result["status"] == "COMPLETED"

    actual = [
        call[0]
        for call in tracker.mock_calls
    ]

    expected = [
        "document_reader.run",
        "chunking_service.create_chunks",
        "vector_service.store_chunks",
        "research_agent.run",
        "script_writer.run",
        "duration_optimizer.run",
        "fact_checker.run",
        "duration_optimizer.get_duration_report",
        "voice_agent.run",
        "voice_agent.close",
        "audio_duration_service.validate_duration"
    ]

    assert actual == expected


def test_same_document_id_used(pipeline):

    agent, tracker = pipeline

    result = execute(agent)

    assert result["status"] == "COMPLETED"

    document_id = result["document_id"]

    assert (
        agent.vector_service.store_chunks.call_args.args[1]
        == document_id
    )

    assert (
        agent.research_agent.run.call_args.kwargs["document_id"]
        == document_id
    )

    assert (
        agent.fact_checker.run.call_args.kwargs["document_id"]
        == document_id
    )


def test_fact_check_receives_original_source(pipeline):

    agent, tracker = pipeline

    execute(agent)

    source = (
        agent.document_reader.run.return_value["full_text"]
    )

    assert (
        agent.fact_checker.run.call_args.kwargs["source_text"]
        == source
    )


def test_corrected_script_reaches_voice_agent(pipeline):

    agent, tracker = pipeline

    corrected = deepcopy(SCRIPT)
    corrected["dialogue"][0]["text"] = (
        "There are 500 books in the library."
    )

    agent.fact_checker.run.return_value = {
        "approved": True,
        "issues": [],
        "corrected_script": corrected
    }

    result = execute(agent)

    assert result["status"] == "COMPLETED"

    agent.voice_agent.run.assert_called_once()
    assert agent.voice_agent.run.call_args.args == (corrected,)
    assert agent.voice_agent.run.call_args.kwargs == {
        "job_id": result["document_id"],
        "overwrite": False,
    }


def test_invalid_script_blocks_pipeline(pipeline):

    agent, tracker = pipeline

    agent.script_writer.run.return_value = {
        "title": "Invalid script",
        "dialogue": []
    }

    result = execute(agent)

    assert result["status"] == "FAILED"

    agent.fact_checker.run.assert_not_called()
    agent.voice_agent.run.assert_not_called()


def test_invalid_optimized_script_blocked(pipeline):

    agent, tracker = pipeline

    agent.duration_optimizer.run.return_value["script"] = {
        "title": "Invalid",
        "dialogue": []
    }

    result = execute(agent)

    assert result["status"] == "FAILED"

    agent.fact_checker.run.assert_not_called()
    agent.voice_agent.run.assert_not_called()


def test_invalid_duration_rejected(pipeline):

    agent, tracker = pipeline

    result = execute(agent, duration=0)

    assert result["status"] == "FAILED"

    agent.document_reader.run.assert_not_called()
    agent.voice_agent.run.assert_not_called()


def test_human_review_blocks_audio(pipeline):

    agent, tracker = pipeline

    agent.fact_checker.run.return_value = {
        "approved": False,
        "issues": ["Unsupported factual claim"],
        "corrected_script": deepcopy(SCRIPT)
    }

    result = execute(agent)

    assert result["status"] == "REVIEW_REQUIRED"
    assert result["issues"]

    agent.voice_agent.run.assert_not_called()


def test_invalid_citation_blocks_audio(pipeline):

    agent, tracker = pipeline

    invalid_script = deepcopy(SCRIPT)

    invalid_script["dialogue"][0]["text"] = (
        "According to page 99, the library has 500 books."
    )

    agent.fact_checker.run.return_value = {
        "approved": True,
        "issues": [],
        "corrected_script": invalid_script
    }

    result = execute(agent)

    assert result["status"] == "REVIEW_REQUIRED"
    assert result["issues"]

    agent.voice_agent.run.assert_not_called()


def test_inconsistent_approval_blocked(pipeline):

    agent, tracker = pipeline

    agent.fact_checker.run.return_value = {
        "approved": True,
        "issues": ["Unresolved factual error"],
        "corrected_script": deepcopy(SCRIPT)
    }

    result = execute(agent)

    assert result["status"] == "REVIEW_REQUIRED"

    agent.voice_agent.run.assert_not_called()


def test_malformed_fact_check_response(pipeline):

    agent, tracker = pipeline

    agent.fact_checker.run.return_value = {
        "approved": True
    }

    result = execute(agent)

    assert result["status"] == "FAILED"
    assert result["failed_stage"] == "FACT_CHECKING"

    agent.voice_agent.run.assert_not_called()


@pytest.mark.parametrize(
    "component,method,stage",
    [
        ("document_reader", "run", "DOCUMENT_EXTRACTION"),
        ("chunking_service", "create_chunks", "CHUNKING"),
        ("vector_service", "store_chunks", "VECTOR_STORAGE"),
        ("research_agent", "run", "RESEARCH"),
        ("script_writer", "run", "SCRIPT_GENERATION"),
        ("duration_optimizer", "run", "DURATION_OPTIMIZATION"),
        ("fact_checker", "run", "FACT_CHECKING"),
        ("voice_agent", "run", "VOICE_GENERATION")
    ]
)
def test_agent_failure_handling(
    pipeline, component, method, stage
):

    agent, tracker = pipeline

    failing_component = getattr(agent, component)

    getattr(
        failing_component, method
    ).side_effect = RuntimeError("Simulated agent failure")

    result = execute(agent)

    assert result["status"] == "FAILED"
    assert result["failed_stage"] == stage

    if component != "voice_agent":
        agent.voice_agent.run.assert_not_called()

    agent.audio_duration_service.validate_duration.assert_not_called()


def test_audio_duration_failure_is_warning(pipeline):

    agent, tracker = pipeline

    agent.audio_duration_service.validate_duration.side_effect = (
        RuntimeError("FFprobe unavailable")
    )

    result = execute(agent)

    assert result["status"] == "COMPLETED"
    assert result["audio_duration_warning"] is not None


def test_resource_cleanup(pipeline):

    agent, tracker = pipeline

    agent.close()

    agent.vector_service.close.assert_called_once()


def test_progress_callback_reports_actual_pipeline_stages(pipeline):
    agent, _ = pipeline
    events = []

    result = execute(agent, progress_callback=events.append)

    assert result["status"] == "COMPLETED"
    stages = [event["stage"] for event in events]
    assert stages[:8] == [
        "DOCUMENT_EXTRACTION",
        "CHUNKING",
        "VECTOR_STORAGE",
        "RESEARCH",
        "SCRIPT_GENERATION",
        "DURATION_OPTIMIZATION",
        "FACT_CHECKING",
        "DURATION_VALIDATION",
    ]
    assert "VOICE_GENERATION" in stages
    assert "AUDIO_DURATION_VALIDATION" in stages
    assert stages[-1] == "COMPLETED"

