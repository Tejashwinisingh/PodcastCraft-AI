import numpy as np
import pytest
import soundfile as sf

from backend import config
from services.lip_sync_service import LipSyncService
from services.studio_face_animation_service import StudioFaceAnimationService


def _timeline():
    rate = 24000
    return {
        "sample_rate": rate,
        "total_samples": rate * 3,
        "segments": [
            {"speaker": "Alex", "start_sample": 2400, "end_sample": 9600},
            {"speaker": "Sarah", "start_sample": 14400, "end_sample": 28800},
        ],
    }


def test_timeline_maps_only_real_speech_turns_to_expected_15fps_ranges():
    ranges, frame_count = StudioFaceAnimationService.speech_frame_ranges(_timeline())

    assert frame_count == 45
    assert [(r["start_frame"], r["end_frame"]) for r in ranges["Alex"]] == [(2, 6)]
    assert [(r["start_frame"], r["end_frame"]) for r in ranges["Sarah"]] == [(9, 18)]


def test_active_speaker_audio_clips_exclude_full_timeline_silence(tmp_path):
    timeline = _timeline()
    ranges, _ = StudioFaceAnimationService.speech_frame_ranges(timeline)
    audio = np.zeros(timeline["total_samples"], dtype=np.float32)
    audio[2400:9600] = 0.25
    audio[14400:28800] = 0.5

    clips, specs = StudioFaceAnimationService._make_active_clips(
        audio, timeline, ranges, tmp_path
    )

    assert set(clips) == {"Alex", "Sarah"}
    assert list(clips["Alex"]) == ["turn_0000"]
    assert list(clips["Sarah"]) == ["turn_0001"]
    for speaker, expected in (("Alex", 0.25), ("Sarah", 0.5)):
        clip, rate = sf.read(clips[speaker][next(iter(clips[speaker]))])
        assert rate == 24000
        assert len(clip) < len(audio)
        turn = specs[speaker][0]
        active_start = turn["start_sample"] - turn["clip_origin_sample"]
        active_end = turn["end_sample"] - turn["clip_origin_sample"]
        assert np.max(np.abs(clip[active_start:active_end])) == pytest.approx(
            expected, abs=0.001
        )
        assert turn["start_frame"] < turn["end_frame"]


def test_generated_turns_are_matched_to_their_own_host():
    generated = {
        ("Alex", "turn_0000"): "alex.mp4",
        ("Sarah", "turn_0001"): "sarah.mp4",
    }
    alex = StudioFaceAnimationService._generated_for_speaker(
        "Alex", [{"key": "turn_0000"}], generated
    )
    sarah = StudioFaceAnimationService._generated_for_speaker(
        "Sarah", [{"key": "turn_0001"}], generated
    )

    assert alex == {"turn_0000": "alex.mp4"}
    assert sarah == {"turn_0001": "sarah.mp4"}


def test_musetalk_preflight_enforces_model_load_vram_budget(monkeypatch):
    monkeypatch.setattr(config, "LOW_RESOURCE_MODE", True)
    monkeypatch.setattr(config, "VIDEO_WIDTH", 854)
    monkeypatch.setattr(config, "VIDEO_HEIGHT", 480)
    monkeypatch.setattr(config, "VIDEO_FPS", 15)
    monkeypatch.setattr(config, "FFMPEG_THREADS", 2)
    monkeypatch.setattr(config, "VIDEO_BATCH_SIZE", 1)
    monkeypatch.setattr("services.lip_sync_service.available_memory_gib", lambda: 6.0)
    monkeypatch.setattr(LipSyncService, "_gpu_memory", lambda: (4096, 3072))

    LipSyncService.preflight()

    monkeypatch.setattr(LipSyncService, "_gpu_memory", lambda: (4096, 3071))
    with pytest.raises(RuntimeError, match="not started"):
        LipSyncService.preflight()

    monkeypatch.setattr(LipSyncService, "_gpu_memory", lambda: (4096, 1023))
    with pytest.raises(RuntimeError, match="not started"):
        LipSyncService.preflight()


def test_musetalk_runtime_monitor_aborts_below_ram_floor(monkeypatch):
    monkeypatch.setattr("services.lip_sync_service.available_memory_gib", lambda: 3.49)

    with pytest.raises(RuntimeError, match="Stopping MuseTalk"):
        LipSyncService._check_runtime_budget()


def test_musetalk_runtime_monitor_aborts_below_vram_floor(monkeypatch):
    monkeypatch.setattr("services.lip_sync_service.available_memory_gib", lambda: 6.0)
    monkeypatch.setattr(LipSyncService, "_gpu_memory", lambda: (4096, 1023))

    with pytest.raises(RuntimeError, match="Stopping MuseTalk"):
        LipSyncService._check_runtime_budget()


def test_musetalk_generation_requires_explicit_opt_in(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "ENABLE_MUSETALK", False)

    with pytest.raises(RuntimeError, match="disabled"):
        LipSyncService.generate_studio_segments({}, tmp_path)


def test_model_weight_presence_and_resource_floors_are_explicit():
    assert LipSyncService.INITIAL_VRAM_FLOOR_MIB > LipSyncService.RUNTIME_VRAM_FLOOR_MIB
    assert "models/musetalkV15/unet.pth" in LipSyncService.REQUIRED_ASSETS
