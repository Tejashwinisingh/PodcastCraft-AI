"""Lightweight unit & geometry checks for the experimental live podcast demo."""
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from backend import config
from services import live_podcast_demo_service as demo
from services.live_demo_wav2lip_worker import (
    _active_speaker_schedule,
    _frame_audio_rms,
    _lower_face_mask,
    _mel_chunk_for_frame,
    _smooth_boxes,
)


ROOT = Path(__file__).resolve().parents[1]


def test_shot_plans_cover_exact_frames_forward_only_without_repeats():
    timeline = {
        "sample_rate": 24000,
        "total_samples": 60 * 24000,
        "segments": [{"speaker": "Alex", "start_sample": 0, "end_sample": 60 * 24000}],
    }
    for seconds in (2, 5, 60):
        shots = demo.build_shot_plan(seconds, timeline)
        assert shots[0]["start_frame"] == 0
        assert shots[-1]["end_frame"] == seconds * 15
        for shot in shots:
            assert shot["source_start_seconds"] >= 6.0
            assert shot["source_start_seconds"] + shot["source_duration_seconds"] <= 20.8
        for prev, curr in zip(shots, shots[1:]):
            assert prev["end_frame"] == curr["start_frame"]
            assert prev["shot_type"] != curr["shot_type"]

    # Two-host 5s preview should place the speaker-switch wide shot before Sarah's turn.
    two_host_5s = demo.build_shot_plan(
        5,
        {
            "sample_rate": 24000,
            "total_samples": 5 * 24000,
            "segments": [
                {"speaker": "Alex", "start_sample": 0, "end_sample": 38400},
                {"speaker": "Sarah", "start_sample": 54400, "end_sample": 120000},
            ],
        },
    )
    assert [s["shot_type"] for s in two_host_5s] == ["alex_closeup", "wide", "sarah_closeup"]
    assert two_host_5s[1]["start_frame"] == 18
    assert two_host_5s[1]["end_frame"] == 34
    assert demo.resolve_source_video(demo.DEFAULT_SOURCE_VIDEO).is_file()


def test_window_trim_keeps_exact_speaker_alignment():
    script = {
        "title": "AI",
        "dialogue": [
            {"speaker": "Alex", "text": "Part one."},
            {"speaker": "Sarah", "text": "Part two."},
        ],
    }
    timeline = {
        "sample_rate": 24000,
        "total_samples": 10 * 24000,
        "segments": [
            {"speaker": "Alex", "start_sample": 0, "end_sample": 4 * 24000},
            {"speaker": "Sarah", "start_sample": 5 * 24000, "end_sample": 10 * 24000},
        ],
    }
    start = demo.choose_window_start(timeline, 5)
    clipped_script, clipped_tl = demo.trim_timeline_and_script(script, timeline, start, 5)
    assert clipped_tl["total_samples"] == 5 * 24000
    assert [s["speaker"] for s in clipped_tl["segments"]] == ["Alex", "Sarah"]
    assert len(clipped_script["dialogue"]) == 2
    assert clipped_tl["segments"][0]["end_sample"] < clipped_tl["segments"][1]["start_sample"]


def test_preflight_blocks_below_3_5_gib_ram_or_1536_mib_vram(monkeypatch):
    monkeypatch.setattr(config, "LOW_RESOURCE_MODE", True)
    monkeypatch.setattr(config, "FFMPEG_THREADS", 2)
    monkeypatch.setattr(config, "VIDEO_BATCH_SIZE", 1)
    monkeypatch.setattr(config, "CPU_THREADS", 4)
    monkeypatch.setattr(config, "MIN_AVAILABLE_MEMORY_GIB", 3.5)
    monkeypatch.setattr(config, "MIN_FREE_VRAM_MIB", 1024)

    monkeypatch.setattr(demo, "available_memory_gib", lambda: 3.49)
    monkeypatch.setattr(demo, "gpu_memory_mib", lambda: (4096, 3700))
    with pytest.raises(RuntimeError, match="Insufficient system RAM"):
        demo.check_resource_preflight()

    monkeypatch.setattr(demo, "available_memory_gib", lambda: 4.5)
    monkeypatch.setattr(demo, "gpu_memory_mib", lambda: (4096, 1535))
    with pytest.raises(RuntimeError, match="Insufficient GPU VRAM"):
        demo.check_resource_preflight()

    monkeypatch.setattr(demo, "gpu_memory_mib", lambda: (4096, 1536))
    info = demo.check_resource_preflight()
    assert info["available_ram_gib"] == 4.5
    assert info["free_vram_mib"] == 1536


def test_worker_helpers_preserve_upper_face_and_schedule_speakers():
    mask = _lower_face_mask(100, 120)
    assert mask.shape == (120, 100, 1)
    assert float(mask[:64].max()) == 0.0
    assert float(mask.max()) == pytest.approx(1.0)

    # Frame 0 centers around col 3, left-padding negative mel indices cleanly.
    mel = np.arange(80 * 30, dtype=np.float32).reshape(80, 30)
    chunk0 = _mel_chunk_for_frame(mel, 0, 15)
    assert chunk0.shape == (80, 16)
    assert float(chunk0[0, 0]) == float(mel[0, 0])
    assert float(chunk0[0, 15]) == float(mel[0, 10])
    assert _mel_chunk_for_frame(mel[:, :12], 20, 15).shape == (80, 16)

    wav = np.zeros(16000, dtype=np.float32)
    wav[:8000] = 0.05
    rms = _frame_audio_rms(wav, frame_count=15, fps=15)
    assert rms[1] > 0.04
    assert rms[12] == 0.0

    smoothed = _smooth_boxes([[0, 0, 10, 10], [10, 10, 20, 20], [0, 0, 10, 10]], window=3)
    assert smoothed.shape == (3, 4)

    tl = {
        "sample_rate": 24000,
        "total_samples": 24000,
        "segments": [
            {"speaker": "Alex", "start_sample": 0, "end_sample": 8000},
            {"speaker": "Sarah", "start_sample": 16000, "end_sample": 24000},
        ],
    }
    sched = _active_speaker_schedule(tl, frame_count=15, fps=15)
    assert sched[:5] == ["Alex"] * 5
    assert sched[5:10] == [None] * 5
    assert sched[10:] == ["Sarah"] * 5


def test_diagnostic_cli_help_exits_zero():
    for script in (
        "tests/test_live_demo_2s.py",
        "tests/test_live_demo_5s.py",
        "tests/test_live_demo_60s.py",
    ):
        res = subprocess.run(
            [sys.executable, str(ROOT / script), "--help"],
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        )
        assert "--podcast-id" in res.stdout
