import json
from pathlib import Path
import sqlite3
import subprocess
import sys

import numpy as np
from PIL import Image
import pytest
import soundfile as sf

from backend import config
from services.animated_video_service import AnimatedVideoService
from services.intelligent_video_renderer import IntelligentVideoRenderer
from services.lip_sync_service import LipSyncService
from services.wav2lip_service import Wav2LipService
from services.wav2lip_studio_service import Wav2LipStudioService
from services.wav2lip_worker import _build_lower_face_mask, _mel_chunk_for_frame


ROOT = Path(__file__).resolve().parents[1]


def _timeline():
    rate = 24000
    return {
        "sample_rate": rate,
        "total_samples": rate * 3,
        "segments": [
            {"speaker": "Alex", "start_sample": 0, "end_sample": 16000},
            {"speaker": "Sarah", "start_sample": 32000, "end_sample": 56000},
        ],
    }


def test_wav2lip_local_assets_and_thresholds_present():
    ffmpeg = Wav2LipService.check_assets()
    assert ffmpeg.is_file()
    assert Wav2LipService.CHECKPOINT.is_file()
    assert Wav2LipService.S3FD_WEIGHTS.is_file()
    assert Wav2LipService.PYTHON.is_file()
    assert Wav2LipService.INITIAL_VRAM_FLOOR_MIB > Wav2LipService.RUNTIME_VRAM_FLOOR_MIB
    assert Wav2LipService.RUNTIME_VRAM_FLOOR_MIB >= 1024
    assert Wav2LipService.RAM_FLOOR_GIB >= 3.5


def test_wav2lip_timeline_validation_and_target_size():
    turns, total = Wav2LipStudioService.active_speaker_turns(_timeline())
    assert total == 72000
    assert len(turns["Alex"]) == 1
    assert len(turns["Sarah"]) == 1
    assert Wav2LipStudioService._even_target_size((235, 35, 555, 355)) == (214, 214)

    bad = _timeline()
    bad["segments"].append({"speaker": "Alex", "start_sample": 50000, "end_sample": 60000})
    with pytest.raises(ValueError, match="Invalid speaker range"):
        Wav2LipStudioService.active_speaker_turns(bad)


def test_wav2lip_preflight_enforces_ram_vram_and_low_resource_limits(monkeypatch):
    monkeypatch.setattr(config, "LOW_RESOURCE_MODE", True)
    monkeypatch.setattr(config, "VIDEO_WIDTH", 854)
    monkeypatch.setattr(config, "VIDEO_HEIGHT", 480)
    monkeypatch.setattr(config, "VIDEO_FPS", 15)
    monkeypatch.setattr(config, "FFMPEG_THREADS", 2)
    monkeypatch.setattr(config, "VIDEO_BATCH_SIZE", 1)
    monkeypatch.setattr(config, "MIN_AVAILABLE_MEMORY_GIB", 3.5)
    monkeypatch.setattr(config, "MIN_FREE_VRAM_MIB", 1024)
    monkeypatch.setattr("services.wav2lip_service.available_memory_gib", lambda: 4.2)
    monkeypatch.setattr(Wav2LipService, "_gpu_memory", lambda: (4096, 1536))

    Wav2LipService.preflight()

    monkeypatch.setattr(Wav2LipService, "_gpu_memory", lambda: (4096, 1535))
    with pytest.raises(RuntimeError, match="not started"):
        Wav2LipService.preflight()

    monkeypatch.setattr(Wav2LipService, "_gpu_memory", lambda: (4096, 2048))
    monkeypatch.setattr("services.wav2lip_service.available_memory_gib", lambda: 3.49)
    with pytest.raises(RuntimeError, match="not started"):
        Wav2LipService.preflight()

    monkeypatch.setattr("services.wav2lip_service.available_memory_gib", lambda: 4.5)
    monkeypatch.setattr(config, "VIDEO_BATCH_SIZE", 2)
    with pytest.raises(RuntimeError, match="batch size 1"):
        Wav2LipService.preflight()


def test_wav2lip_runtime_monitor_aborts_below_ram_or_vram_floor(monkeypatch):
    monkeypatch.setattr(config, "MIN_AVAILABLE_MEMORY_GIB", 3.5)
    monkeypatch.setattr(config, "MIN_FREE_VRAM_MIB", 1024)
    monkeypatch.setattr("services.wav2lip_service.available_memory_gib", lambda: 3.49)
    with pytest.raises(RuntimeError, match="Stopping Wav2Lip"):
        Wav2LipService._check_runtime_budget()

    monkeypatch.setattr("services.wav2lip_service.available_memory_gib", lambda: 4.5)
    monkeypatch.setattr(Wav2LipService, "_gpu_memory", lambda: (4096, 1023))
    with pytest.raises(RuntimeError, match="Stopping Wav2Lip"):
        Wav2LipService._check_runtime_budget()


def test_wav2lip_and_musetalk_remain_opt_in_by_default(monkeypatch, tmp_path):
    assert config.ENABLE_MUSETALK is False
    assert config.ENABLE_WAV2LIP is False

    monkeypatch.setattr(config, "ENABLE_WAV2LIP", False)
    with pytest.raises(RuntimeError, match="disabled"):
        Wav2LipService.generate_studio_tracks(
            audio_path=tmp_path / "a.wav",
            total_samples_24k=24000,
            frame_count=15,
            speakers={},
            work_dir=tmp_path,
        )
    with pytest.raises(RuntimeError, match="disabled"):
        Wav2LipStudioService.generate(tmp_path / "a.wav", _timeline(), [], tmp_path)

    monkeypatch.setattr(config, "ENABLE_MUSETALK", False)
    with pytest.raises(RuntimeError, match="disabled"):
        LipSyncService.generate_studio_segments({}, tmp_path)


def test_worker_mask_protects_eyes_and_mel_chunk_pads_exact_shape():
    mask = _build_lower_face_mask(180, 210)
    assert mask.shape == (210, 180, 1)
    assert float(mask[:84].max()) == 0.0
    assert float(mask.max()) == pytest.approx(1.0)
    assert float(mask[:, 0].max()) == pytest.approx(0.0, abs=0.05)

    mel = np.ones((80, 10), dtype=np.float32)
    chunk = _mel_chunk_for_frame(mel, frame_index=74, fps=15)
    assert chunk.shape == (80, 16)


def test_renderer_passes_only_active_speaker_face_frame(monkeypatch, tmp_path):
    # 0.4s at 24 kHz = 6 frames at 15 FPS:
    # frames 0..1 Alex, frame 2 silence, frames 3..5 Sarah.
    rate = 24000
    total = int(rate * 0.4)
    audio = tmp_path / "short.wav"
    sf.write(audio, np.zeros(total, dtype=np.float32), rate)

    timeline = {
        "sample_rate": rate,
        "total_samples": total,
        "segments": [
            {"speaker": "Alex", "start_sample": 0, "end_sample": 3200},
            {"speaker": "Sarah", "start_sample": 4800, "end_sample": total},
        ],
    }
    scenes = [
        {"segment_id": 0, "speaker": "Alex", "title": "A", "visual_type": "concept_cards", "labels": ["X"]},
        {"segment_id": 1, "speaker": "Sarah", "title": "B", "visual_type": "concept_cards", "labels": ["Y"]},
    ]
    environment = {"environment": "technology_studio", "name": "Tech Studio", "host_style": "professional", "accent": "#2563EB"}
    hosts = {"voice_mode": "dual", "hosts": [{"name": "Alex"}, {"name": "Sarah"}]}

    alex_patch = Image.new("RGB", (214, 214), (255, 0, 0))
    sarah_patch = Image.new("RGB", (214, 214), (0, 255, 0))
    seen_speakers = []

    monkeypatch.setattr(IntelligentVideoRenderer, "open_face_streams", staticmethod(lambda _anim: {"Alex": {}, "Sarah": {}}))
    monkeypatch.setattr(
        IntelligentVideoRenderer,
        "read_face_frames",
        staticmethod(lambda _streams: {
            "Alex": {"frame": alex_patch, "box": (235, 35, 555, 355)},
            "Sarah": {"frame": sarah_patch, "box": (780, 20, 1100, 340)},
        }),
    )
    monkeypatch.setattr(IntelligentVideoRenderer, "close_face_streams", staticmethod(lambda _streams: None))

    renderer = IntelligentVideoRenderer()
    orig_render = renderer.renderer.render

    def capture_render(*args, **kwargs):
        seen_speakers.append(sorted((kwargs.get("studio_face_frames") or {}).keys()))
        return orig_render(*args, **kwargs)

    monkeypatch.setattr(renderer.renderer, "render", capture_render)

    result = renderer.run(
        plan={
            "scenes": scenes,
            "studio_image": str(ROOT / "assets/studio/podcast_studio.webp"),
            "studio_animation": {
                "studio_image": str(ROOT / "assets/studio/podcast_studio.webp"),
                "hosts": {"Alex": {}, "Sarah": {}},
                "active_speaker_only": True,
            },
        },
        environment=environment,
        hosts=hosts,
        timeline=timeline,
        audio_path=audio,
        output_path=tmp_path / "out.mp4",
    )

    assert result["status"] == "COMPLETED"
    assert seen_speakers == [["Alex"], ["Alex"], [], ["Sarah"], ["Sarah"], ["Sarah"]]


def test_animated_video_service_routes_opt_in_wav2lip_without_musetalk(monkeypatch, tmp_path):
    import services.database as database
    from services.database import get_connection, initialize_database
    from services.media_storage_service import MediaStorageService

    db_path = tmp_path / "test.db"
    monkeypatch.setattr(database, "DB_PATH", db_path)
    initialize_database()

    podcast_id = "11111111-1111-1111-1111-111111111111"
    audio_file = tmp_path / "audio.mp3"
    audio_file.write_bytes(b"ID3mock")
    script = {
        "title": "Understanding AI",
        "dialogue": [
            {"speaker": "Alex", "text": "Hello."},
            {"speaker": "Sarah", "text": "Hi."},
        ],
    }
    timeline = {
        "sample_rate": 24000,
        "total_samples": 24000,
        "segments": [
            {"speaker": "Alex", "start_sample": 0, "end_sample": 12000},
            {"speaker": "Sarah", "start_sample": 12000, "end_sample": 24000},
        ],
    }
    with get_connection() as conn:
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                "INSERT INTO podcasts (id, title, document_name, script, audio_path, total_segments, status, created_at) VALUES (?, ?, ?, ?, ?, ?, 'COMPLETED', '2026-12-17T00:00:00Z')",
                (podcast_id, "Understanding AI", "doc.pdf", json.dumps(script), str(audio_file), 2),
            )
            conn.execute(
                "INSERT INTO podcast_timelines (podcast_id, sample_rate, total_samples, timeline_json) VALUES (?, ?, ?, ?)",
                (podcast_id, 24000, 24000, json.dumps(timeline)),
            )
            MediaStorageService.save_media(conn, podcast_id, "audio", audio_file)

    called = {"musetalk": 0, "wav2lip": 0}

    def fake_musetalk(*_args, **_kwargs):
        called["musetalk"] += 1
        return {"hosts": {}, "animation_model": "MuseTalk 1.5"}

    def fake_wav2lip(*_args, **_kwargs):
        called["wav2lip"] += 1
        return {"hosts": {}, "animation_model": "Wav2Lip-SD-GAN", "active_speaker_only": True}

    def fake_render(_self, **kwargs):
        out = Path(kwargs["output_path"])
        out.write_bytes(b"fake mp4")
        return {"video_path": str(out), "duration": 1.0}

    monkeypatch.setattr("services.animated_video_service.StudioFaceAnimationService.generate", fake_musetalk)
    monkeypatch.setattr("services.animated_video_service.Wav2LipStudioService.generate", fake_wav2lip)
    monkeypatch.setattr("services.animated_video_service.IntelligentVideoRenderer.run", fake_render)

    monkeypatch.setattr(config, "ENABLE_MUSETALK", False)
    monkeypatch.setattr(config, "ENABLE_WAV2LIP", False)
    off_result = AnimatedVideoService.generate(podcast_id, studio_mode="podcast")
    assert off_result["lip_sync"] == "disabled_by_default_for_resource_safety"
    assert called == {"musetalk": 0, "wav2lip": 0}

    monkeypatch.setattr(config, "ENABLE_WAV2LIP", True)
    on_result = AnimatedVideoService.generate(podcast_id, studio_mode="podcast")
    assert on_result["lip_sync"] == "wav2lip"
    assert called == {"musetalk": 0, "wav2lip": 1}


def test_wav2lip_preview_cli_help_exits_cleanly():
    result = subprocess.run(
        [sys.executable, str(ROOT / "tests/test_wav2lip_preview.py"), "--help"],
        capture_output=True,
        text=True,
        check=True,
        timeout=10,
    )
    assert "--wav2lip" in result.stdout
