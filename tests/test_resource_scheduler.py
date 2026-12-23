import pytest

from backend import config
from services import resource_scheduler
from services.resource_scheduler import ResourceUnavailableError


def test_low_memory_defers_without_locking(monkeypatch):
    monkeypatch.setattr(config, "MIN_AVAILABLE_MEMORY_GIB", 3.5)
    monkeypatch.setattr(resource_scheduler, "available_memory_gib", lambda: 2.0)

    lease, message = resource_scheduler.acquire_resource_slot()

    assert lease is None
    assert "2.0 GiB available" in message


def test_resource_slot_is_exclusive_and_released(monkeypatch):
    monkeypatch.setattr(config, "MAX_CONCURRENT_JOBS", 1)
    monkeypatch.setattr(resource_scheduler, "available_memory_gib", lambda: 6.0)

    first, message = resource_scheduler.acquire_resource_slot()
    assert first is not None
    assert message is None
    try:
        denied, reason = resource_scheduler.acquire_resource_slot()
        assert denied is None
        assert "another resource-intensive operation" in reason
    finally:
        first.release()

    second, message = resource_scheduler.acquire_resource_slot()
    assert second is not None
    assert message is None
    second.release()


def test_low_vram_defers_gpu_work(monkeypatch):
    monkeypatch.setattr(config, "MIN_AVAILABLE_MEMORY_GIB", 3.5)
    monkeypatch.setattr(config, "MIN_FREE_VRAM_MIB", 1024)
    monkeypatch.setattr(resource_scheduler, "available_memory_gib", lambda: 6.0)
    monkeypatch.setattr(resource_scheduler, "available_vram_mib", lambda: 900)

    lease, message = resource_scheduler.acquire_resource_slot(require_gpu=True)

    assert lease is None
    assert "900 MiB free" in message


def test_synchronous_video_api_shares_worker_slot(monkeypatch):
    monkeypatch.setattr(config, "MAX_CONCURRENT_JOBS", 1)
    monkeypatch.setattr(config, "MIN_AVAILABLE_MEMORY_GIB", 3.5)
    monkeypatch.setattr(resource_scheduler, "available_memory_gib", lambda: 6.0)
    first, _ = resource_scheduler.acquire_resource_slot()
    assert first is not None
    try:
        from services.video_service import VideoService
        with pytest.raises(ResourceUnavailableError):
            VideoService.generate_video("not-a-valid-podcast-id")
    finally:
        first.release()
