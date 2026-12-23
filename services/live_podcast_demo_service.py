"""Experimental moving-studio live podcast demo pipeline (isolated from production).

Uses the moving studio video source (`/home/tejashwini/Downloads/studio1.mp4`),
reads completed podcast audio and speaker timeline read-only from SQLite, builds
a forward-only multi-camera shot plan (wide two-shots, active-speaker close-ups,
and listener reaction shots), extracts 854x480 @ 15 FPS shot streams via FFmpeg
(never loading 4K frames into Python RAM), and drives active-speaker-only
Wav2Lip synthesis under strict RAM/VRAM monitoring.
"""
import json
import math
import os
from pathlib import Path
import resource
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time

from backend import config
from services.resource_scheduler import acquire_resource_slot, available_memory_gib


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE_VIDEO = Path("/home/tejashwini/Downloads/studio1.mp4")
FALLBACK_SOURCE_VIDEO = (
    ROOT / "assets" / "motions" / "shared_studio" / "reference.mp4"
)
DEFAULT_WORKING_COPY = ROOT / "outputs" / "live_podcast_demo" / "studio1_480p15.mp4"
DEFAULT_PODCAST_ID = "7eefd22c-60c0-493a-8943-1c79342457cc"

WAV2LIP_DIR = ROOT / "models" / "lip_sync" / "Wav2Lip"
WAV2LIP_PYTHON = ROOT / ".venv-video" / "bin" / "python"
WAV2LIP_WORKER = ROOT / "services" / "live_demo_wav2lip_worker.py"
WAV2LIP_CHECKPOINT = WAV2LIP_DIR / "checkpoints" / "Wav2Lip-SD-GAN.pt"
S3FD_WEIGHTS = WAV2LIP_DIR / "face_detection" / "detection" / "sfd" / "s3fd.pth"

WIDTH = 854
HEIGHT = 480
FPS = 15
SAMPLE_RATE = 24000
FFMPEG_THREADS = 2
CPU_THREADS = 4
BATCH_SIZE = 1

RAM_FLOOR_GIB = 3.5
INITIAL_VRAM_FLOOR_MIB = 1536
RUNTIME_VRAM_FLOOR_MIB = 1024

# Memory footprint estimate derived from local component profiling:
# Python + torch + librosa + Wav2Lip-SD-GAN.pt + FFmpeg ~0.95-1.20 GiB RAM;
# CUDA context + cuDNN + batch-1 Wav2Lip ~450-800 MiB VRAM.
ESTIMATED_ADDITIONAL_RAM_GIB = 1.2
ESTIMATED_ADDITIONAL_VRAM_MIB = 800

# 4K (3840x2160) crop filters streamed directly by FFmpeg to 854x480 @ 15 FPS.
SHOT_FILTERS = {
    "wide": f"fps={FPS},scale={WIDTH}:{HEIGHT}:flags=lanczos",
    "alex_closeup": f"fps={FPS},crop=1440:810:620:480,scale={WIDTH}:{HEIGHT}:flags=lanczos",
    "sarah_closeup": f"fps={FPS},crop=1440:810:2150:540,scale={WIDTH}:{HEIGHT}:flags=lanczos",
}

SHOT_VISIBLE_HOSTS = {
    "wide": ("Alex", "Sarah"),
    "alex_closeup": ("Alex",),
    "sarah_closeup": ("Sarah",),
}


def resolve_source_video(source_video=DEFAULT_SOURCE_VIDEO):
    """Resolve the studio footage path, falling back to the checked-in copy for default path."""
    source = Path(source_video)
    if (
        not source.is_file()
        and source == Path(DEFAULT_SOURCE_VIDEO)
        and FALLBACK_SOURCE_VIDEO.is_file()
    ):
        return FALLBACK_SOURCE_VIDEO
    return source


def check_local_assets(source_video=DEFAULT_SOURCE_VIDEO):
    source = resolve_source_video(source_video)
    if not source.is_file():
        raise FileNotFoundError(f"Moving studio source video not found: {source}")
    for path in (
        WAV2LIP_PYTHON,
        WAV2LIP_WORKER,
        WAV2LIP_CHECKPOINT,
        S3FD_WEIGHTS,
        WAV2LIP_DIR / "audio.py",
        WAV2LIP_DIR / "hparams.py",
    ):
        if not path.is_file():
            raise FileNotFoundError(
                f"Required local Wav2Lip asset is missing (no download attempted): {path}"
            )
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        raise RuntimeError("FFmpeg and FFprobe must be available in the current Nix shell.")
    return Path(ffmpeg).resolve(), Path(ffprobe).resolve()


def gpu_memory_mib():
    result = subprocess.run(
        [
            "nvidia-smi",
            "--query-gpu=memory.total,memory.free",
            "--format=csv,noheader,nounits",
        ],
        capture_output=True,
        text=True,
        timeout=2,
        check=True,
    )
    rows = []
    for line in result.stdout.splitlines():
        if line.strip():
            total, free = (int(value.strip()) for value in line.split(",", 1))
            rows.append((total, free))
    if not rows:
        raise RuntimeError("NVIDIA VRAM telemetry returned no GPUs.")
    return max(rows, key=lambda row: row[1])


def check_resource_preflight():
    """Verify RAM, VRAM, swap/low-resource limits, and capacity estimate."""
    if not config.LOW_RESOURCE_MODE:
        raise RuntimeError("Live demo requires LOW_RESOURCE_MODE=true.")
    if config.FFMPEG_THREADS > FFMPEG_THREADS or config.VIDEO_BATCH_SIZE != BATCH_SIZE:
        raise RuntimeError("Live demo requires <=2 FFmpeg threads and batch size 1.")
    if config.CPU_THREADS > CPU_THREADS:
        raise RuntimeError("Live demo requires CPU_THREADS <= 4.")

    ram_floor = max(RAM_FLOOR_GIB, config.MIN_AVAILABLE_MEMORY_GIB)
    available_ram = available_memory_gib()
    if available_ram is None:
        raise RuntimeError("Cannot read /proc/meminfo MemAvailable; refusing model load.")
    if available_ram < ram_floor:
        raise RuntimeError(
            f"Insufficient system RAM: {available_ram:.2f} GiB available; "
            f"{ram_floor:.1f} GiB minimum required (estimated model+render need: "
            f"~{ESTIMATED_ADDITIONAL_RAM_GIB:.1f} GiB, swap disabled)."
        )

    vram_floor = max(INITIAL_VRAM_FLOOR_MIB, config.MIN_FREE_VRAM_MIB)
    try:
        total_vram, free_vram = gpu_memory_mib()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        raise RuntimeError(f"NVIDIA VRAM telemetry unavailable: {error}") from None
    if total_vram < 3500 or free_vram < vram_floor:
        raise RuntimeError(
            f"Insufficient GPU VRAM: {free_vram} MiB free of {total_vram} MiB; "
            f"{vram_floor} MiB minimum required (estimated need: ~{ESTIMATED_ADDITIONAL_VRAM_MIB} MiB)."
        )
    return {
        "available_ram_gib": round(available_ram, 3),
        "total_vram_mib": total_vram,
        "free_vram_mib": free_vram,
        "estimated_additional_ram_gib": ESTIMATED_ADDITIONAL_RAM_GIB,
        "estimated_additional_vram_mib": ESTIMATED_ADDITIONAL_VRAM_MIB,
    }


def _process_tree_snapshot(root_pid):
    records = {}
    try:
        entries = os.listdir("/proc")
    except OSError:
        return {}
    for entry in entries:
        if not entry.isdigit():
            continue
        proc = Path("/proc") / entry
        try:
            stat = (proc / "stat").read_text()
            fields = stat[stat.rfind(")") + 2 :].split()
            if len(fields) < 3:
                continue
            parent_pid = int(fields[1])
            process_group = int(fields[2])
            for line in (proc / "status").read_text().splitlines():
                if line.startswith("VmRSS:"):
                    records[int(entry)] = (
                        parent_pid,
                        process_group,
                        int(line.split()[1]),
                    )
                    break
        except (OSError, ValueError, IndexError):
            continue
    selected = {root_pid}
    changed = True
    while changed:
        changed = False
        for pid, (parent, _, _) in records.items():
            if parent in selected and pid not in selected:
                selected.add(pid)
                changed = True
    return {pid: records[pid] for pid in selected if pid in records}


def process_tree_rss_mib(root_pid):
    return sum(row[2] for row in _process_tree_snapshot(root_pid).values()) / 1024.0


def terminate_process_tree(process):
    records = _process_tree_snapshot(process.pid)
    groups = {row[1] for row in records.values()}
    for group in groups:
        try:
            os.killpg(group, signal.SIGTERM)
        except ProcessLookupError:
            pass
    try:
        process.wait(timeout=2)
    except subprocess.TimeoutExpired:
        pass
    for group in groups:
        try:
            os.killpg(group, signal.SIGKILL)
        except ProcessLookupError:
            pass
    try:
        process.wait(timeout=2)
    except subprocess.TimeoutExpired:
        pass


def load_podcast_readonly(podcast_id, audio_output):
    database = ROOT / "data" / "podcastcraft.db"
    if not database.is_file():
        raise FileNotFoundError("Podcast database was not found.")
    connection = sqlite3.connect(
        f"file:{database.resolve()}?mode=ro", uri=True, timeout=5
    )
    connection.row_factory = sqlite3.Row
    try:
        row = connection.execute(
            """SELECT p.script, m.id AS media_id, t.timeline_json
               FROM podcasts p
               JOIN podcast_media m ON m.podcast_id = p.id
                    AND m.media_type = 'audio'
               JOIN podcast_timelines t ON t.podcast_id = p.id
               WHERE p.id = ? AND p.status = 'COMPLETED'
               AND NOT EXISTS (
                   SELECT 1 FROM privacy_quarantine q
                   WHERE q.audio_id = p.id AND q.status = 'QUARANTINED'
               )""",
            (podcast_id,),
        ).fetchone()
        if row is None:
            raise ValueError("Completed, non-quarantined podcast audio was not found.")
        with connection.blobopen(
            "podcast_media", "media_data", row["media_id"], readonly=True
        ) as media:
            with Path(audio_output).open("wb") as target:
                while chunk := media.read(1024 * 1024):
                    target.write(chunk)
        return json.loads(row["script"]), json.loads(row["timeline_json"])
    finally:
        connection.close()


def choose_window_start(timeline, duration_seconds):
    total_samples = int(timeline["total_samples"])
    clip_samples = int(duration_seconds * SAMPLE_RATE)
    if total_samples < clip_samples:
        raise ValueError(
            f"Podcast audio is shorter than {duration_seconds}s; refusing to pad."
        )
    if duration_seconds >= 60:
        return 0
    segments = timeline["segments"]
    transition = next(
        (
            int(segments[index]["start_sample"])
            for index in range(1, len(segments))
            if segments[index]["speaker"] != segments[index - 1]["speaker"]
        ),
        0,
    )
    lead = 1.0 if duration_seconds <= 2 else 2.0
    start = max(0, transition - int(lead * SAMPLE_RATE))
    return min(start, total_samples - clip_samples)


def trim_timeline_and_script(script, timeline, start_sample, duration_seconds):
    segments = timeline.get("segments") or []
    dialogue = script.get("dialogue") or []
    if len(segments) != len(dialogue):
        raise ValueError("Podcast dialogue and audio timeline do not align.")
    if int(timeline.get("sample_rate", 0)) != SAMPLE_RATE:
        raise ValueError("Expected a 24 kHz podcast timeline.")

    clip_samples = int(duration_seconds * SAMPLE_RATE)
    end_sample = start_sample + clip_samples
    if end_sample > int(timeline["total_samples"]):
        raise ValueError("Requested clip window exceeds podcast duration.")

    clipped_segments = []
    clipped_dialogue = []
    for index, segment in enumerate(segments):
        original_start = int(segment["start_sample"])
        original_end = int(segment["end_sample"])
        left = max(original_start, start_sample)
        right = min(original_end, end_sample)
        if right <= left:
            continue
        if segment["speaker"] != dialogue[index]["speaker"]:
            raise ValueError("Dialogue speaker and timeline speaker mismatch.")
        clipped = {
            "speaker": segment["speaker"],
            "start_sample": left - start_sample,
            "end_sample": right - start_sample,
        }
        clipped_segments.append(clipped)
        clipped_dialogue.append(dict(dialogue[index]))

    if not clipped_segments:
        raise ValueError("Selected audio window contains no dialogue.")

    clipped_script = dict(script)
    clipped_script["dialogue"] = clipped_dialogue
    clipped_timeline = {
        "sample_rate": SAMPLE_RATE,
        "total_samples": clip_samples,
        "duration": duration_seconds,
        "segments": clipped_segments,
    }
    return clipped_script, clipped_timeline


def extract_audio_window(ffmpeg, source_audio, output_wav, start_seconds, duration_seconds):
    clip_samples = int(duration_seconds * SAMPLE_RATE)
    subprocess.run(
        [
            str(ffmpeg),
            "-nostdin",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-threads",
            str(FFMPEG_THREADS),
            "-filter_threads",
            str(FFMPEG_THREADS),
            "-ss",
            f"{start_seconds:.6f}",
            "-i",
            str(source_audio),
            "-t",
            str(duration_seconds),
            "-af",
            f"aresample={SAMPLE_RATE},atrim=end_sample={clip_samples}",
            "-ac",
            "1",
            "-ar",
            str(SAMPLE_RATE),
            "-c:a",
            "pcm_s16le",
            str(output_wav),
        ],
        check=True,
        timeout=30,
    )


def build_shot_plan(duration_seconds, timeline):
    """Build forward-only camera shots matched to speaker turns and clean spans.

    Uses source timestamps in [6.2s, 20.5s] of `studio1.mp4` where Sarah's hands
    do not cross her face and both hosts exhibit natural blinks and head motion.
    """
    frame_count = int(duration_seconds * FPS)
    if duration_seconds == 2:
        specs = [("wide", 0, frame_count, 9.5)]
    elif duration_seconds == 5:
        segments = timeline.get("segments") or []
        sr = int(timeline.get("sample_rate") or SAMPLE_RATE)
        if len(segments) >= 2 and segments[0]["speaker"] != segments[1]["speaker"]:
            seg0_end = round(int(segments[0]["end_sample"]) * FPS / sr)
            seg1_start = round(int(segments[1]["start_sample"]) * FPS / sr)
            split2 = min(frame_count - 10, max(20, seg1_start))
            split1 = min(split2 - 8, max(16, seg0_end - 6))
        else:
            split1 = min(frame_count - 2, max(15, round(1.2 * FPS)))
            split2 = min(frame_count - 1, max(split1 + 10, round(2.27 * FPS)))
        specs = [
            ("alex_closeup", 0, split1, 10.0),
            # 10.60s-11.67s keeps Sarah naturally closed during the speaker pause
            # while Sarah's full speech plays in close-up (split2..end).
            ("wide", split1, split2, 10.6),
            ("sarah_closeup", split2, frame_count, 14.0),
        ]
    elif duration_seconds == 60:
        # Turn boundaries in [0, 60s] of 7eefd22c:
        # Alex 0-10.57, Sarah 10.97-30.23, Alex 30.62-34.90,
        # Sarah 35.30-46.48, Alex 46.88-51.83, Sarah 52.23-60.00.
        specs = [
            ("wide", 0, 60, 6.2),
            ("alex_closeup", 60, 162, 10.5),
            ("wide", 162, 234, 11.5),
            ("sarah_closeup", 234, 345, 6.5),
            ("alex_closeup", 345, 396, 7.0),   # natural listener reaction shot
            ("sarah_closeup", 396, 456, 14.5),
            ("alex_closeup", 456, 526, 14.8),
            ("wide", 526, 609, 14.5),
            ("sarah_closeup", 609, 699, 13.8),
            ("wide", 699, 780, 6.5),
            ("sarah_closeup", 780, 849, 15.2),
            ("wide", 849, 900, 16.8),
        ]
    else:
        raise ValueError(f"Unsupported diagnostic duration: {duration_seconds}s")

    shots = []
    cursor = 0
    for index, (shot_type, start_frame, end_frame, source_start) in enumerate(specs):
        if shot_type not in SHOT_FILTERS:
            raise ValueError(f"Unsupported shot type: {shot_type}")
        if start_frame != cursor or not start_frame < end_frame <= frame_count:
            raise ValueError("Shot plan frames are not contiguous.")
        shot_frames = end_frame - start_frame
        shot_seconds = shot_frames / FPS
        if source_start < 6.0 or source_start + shot_seconds > 20.8:
            raise ValueError("Shot source range falls outside clean studio1.mp4 span.")
        if shots and shots[-1]["shot_type"] == shot_type:
            raise ValueError("Consecutive identical shot types are disallowed.")
        shots.append(
            {
                "index": index,
                "shot_type": shot_type,
                "start_frame": start_frame,
                "end_frame": end_frame,
                "frame_count": shot_frames,
                "source_start_seconds": round(source_start, 3),
                "source_duration_seconds": round(shot_seconds, 3),
                "visible_hosts": list(SHOT_VISIBLE_HOSTS[shot_type]),
            }
        )
        cursor = end_frame
    if cursor != frame_count:
        raise ValueError("Shot plan does not cover the full frame count.")
    if not timeline.get("segments"):
        raise ValueError("Empty speaker timeline.")
    return shots


def prepare_shot_clips(
    ffmpeg,
    shots,
    source_video,
    working_wide_copy,
    work_dir,
):
    """Extract lightweight 854x480 @ 15 FPS clips via FFmpeg streaming."""
    work_dir = Path(work_dir)
    prepared = []
    for shot in shots:
        shot_type = shot["shot_type"]
        # Use existing 854x480 working copy for wide shots when present; stream
        # close-ups directly from 4K so FFmpeg crops before downscaling.
        input_path = (
            working_wide_copy
            if shot_type == "wide" and Path(working_wide_copy).is_file()
            else source_video
        )
        vf = (
            f"fps={FPS}"
            if input_path == working_wide_copy and shot_type == "wide"
            else SHOT_FILTERS[shot_type]
        )
        clip_path = work_dir / f"shot_{shot['index']:02d}_{shot_type}.mp4"
        subprocess.run(
            [
                str(ffmpeg),
                "-nostdin",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-threads",
                str(FFMPEG_THREADS),
                "-filter_threads",
                str(FFMPEG_THREADS),
                "-ss",
                f"{shot['source_start_seconds']:.3f}",
                "-i",
                str(input_path),
                "-vf",
                vf,
                "-frames:v",
                str(shot["frame_count"]),
                "-an",
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                "-crf",
                "16",
                "-threads",
                str(FFMPEG_THREADS),
                "-pix_fmt",
                "yuv420p",
                str(clip_path),
            ],
            check=True,
            timeout=60,
        )
        prepared.append({**shot, "clip_path": str(clip_path)})

    # Cross-timestamp static resting refs cause head-pose ghosting under Wav2Lip;
    # rely on each frame's own upper-face reference and silent-pause framing instead.
    return prepared, {}


def ensure_working_copy(ffmpeg, ffprobe, source_video=DEFAULT_SOURCE_VIDEO, working_copy=DEFAULT_WORKING_COPY):
    source = resolve_source_video(source_video)
    working_copy = Path(working_copy)
    if working_copy.is_file():
        return working_copy
    working_copy.parent.mkdir(parents=True, exist_ok=True)
    partial = working_copy.with_suffix(".partial.mp4")
    subprocess.run(
        [
            str(ffmpeg),
            "-nostdin",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-threads",
            str(FFMPEG_THREADS),
            "-filter_threads",
            str(FFMPEG_THREADS),
            "-i",
            str(source),
            "-vf",
            f"fps={FPS},scale={WIDTH}:{HEIGHT}:flags=lanczos",
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "fast",
            "-crf",
            "18",
            "-threads",
            str(FFMPEG_THREADS),
            "-pix_fmt",
            "yuv420p",
            str(partial),
        ],
        check=True,
        timeout=120,
    )
    partial.replace(working_copy)
    return working_copy


def ffprobe_media(ffprobe, path):
    result = subprocess.run(
        [
            str(ffprobe),
            "-v",
            "error",
            "-count_frames",
            "-show_entries",
            "format=duration,size:stream=codec_type,codec_name,width,height,duration,start_time,r_frame_rate,avg_frame_rate,nb_read_frames",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        timeout=20,
        check=True,
    )
    return json.loads(result.stdout)


def verify_rendered_mp4(ffprobe, output_path, expected_seconds):
    probe = ffprobe_media(ffprobe, output_path)
    video = next((s for s in probe["streams"] if s["codec_type"] == "video"), None)
    audio = next((s for s in probe["streams"] if s["codec_type"] == "audio"), None)
    if video is None or audio is None:
        raise RuntimeError("Generated MP4 must contain both video and audio streams.")
    if (video["width"], video["height"]) != (WIDTH, HEIGHT):
        raise RuntimeError(f"Unexpected resolution: {video['width']}x{video['height']}")
    if video.get("codec_name") != "h264" or audio.get("codec_name") != "aac":
        raise RuntimeError(
            f"Unexpected codecs: video={video.get('codec_name')}, audio={audio.get('codec_name')}"
        )
    expected_frames = int(expected_seconds * FPS)
    if (
        video["r_frame_rate"] != f"{FPS}/1"
        or video["avg_frame_rate"] != f"{FPS}/1"
        or int(video["nb_read_frames"]) != expected_frames
    ):
        raise RuntimeError(
            f"Expected {expected_frames} frames at {FPS}/1 FPS, got "
            f"{video.get('nb_read_frames')} ({video.get('r_frame_rate')}, {video.get('avg_frame_rate')})."
        )
    v_dur = float(video["duration"])
    a_dur = float(audio["duration"])
    c_dur = float(probe["format"]["duration"])
    v_start = float(video["start_time"])
    a_start = float(audio["start_time"])
    delta = max(abs(v_dur - a_dur), abs(v_start - a_start))
    if abs(v_dur - expected_seconds) > 0.05:
        raise RuntimeError(f"Video duration {v_dur:.3f}s != {expected_seconds}s")
    if delta > 0.1:
        raise RuntimeError(f"A/V sync delta {delta:.3f}s exceeds 100 ms limit.")
    return {
        "resolution": f"{video['width']}x{video['height']}",
        "video_codec": video["codec_name"],
        "audio_codec": audio["codec_name"],
        "frame_rate": video["r_frame_rate"],
        "frames": int(video["nb_read_frames"]),
        "video_duration_seconds": round(v_dur, 4),
        "audio_duration_seconds": round(a_dur, 4),
        "container_duration_seconds": round(c_dur, 4),
        "av_delta_seconds": round(delta, 4),
        "file_size_bytes": Path(output_path).stat().st_size,
    }


def _save_diagnostic_frames(ffmpeg, video_path, frame_dir, duration_seconds):
    frame_dir = Path(frame_dir)
    if frame_dir.exists():
        shutil.rmtree(frame_dir)
    frame_dir.mkdir(parents=True, exist_ok=True)
    total_frames = int(duration_seconds * FPS)
    indices = sorted(
        {
            0,
            min(total_frames - 1, total_frames // 5),
            min(total_frames - 1, (2 * total_frames) // 5),
            min(total_frames - 1, (3 * total_frames) // 5),
            min(total_frames - 1, (4 * total_frames) // 5),
            total_frames - 1,
        }
    )
    expr = "+".join(f"eq(n\\,{idx})" for idx in indices)
    subprocess.run(
        [
            str(ffmpeg),
            "-nostdin",
            "-hide_banner",
            "-loglevel",
            "error",
            "-threads",
            str(FFMPEG_THREADS),
            "-filter_threads",
            str(FFMPEG_THREADS),
            "-i",
            str(video_path),
            "-vf",
            f"select={expr}",
            "-vsync",
            "0",
            str(frame_dir / "frame_%02d.png"),
        ],
        check=True,
        timeout=20,
    )
    return sorted(frame_dir.glob("frame_*.png"))


def run_live_demo_pipeline(
    *,
    duration_seconds,
    output_path,
    podcast_id=DEFAULT_PODCAST_ID,
    source_video=DEFAULT_SOURCE_VIDEO,
    working_copy=DEFAULT_WORKING_COPY,
    timeout_seconds=180,
    overwrite=False,
    save_frames_dir=None,
):
    """Run guarded moving-studio Wav2Lip live podcast generation in an isolated worker."""
    ffmpeg, ffprobe = check_local_assets(source_video)
    output_path = Path(output_path).resolve()
    partial_path = output_path.with_name(output_path.stem + ".partial.mp4")
    if not overwrite and (output_path.exists() or partial_path.exists()):
        raise FileExistsError(f"Refusing to overwrite existing output: {output_path}")
    if overwrite:
        partial_path.unlink(missing_ok=True)
        output_path.unlink(missing_ok=True)

    lease, reason = acquire_resource_slot(require_gpu=True)
    if lease is None:
        raise RuntimeError(reason)

    stats = {
        "minimum_ram_gib": None,
        "peak_gpu_used_mib": 0,
        "total_vram_mib": None,
        "peak_group_rss_mib": 0.0,
    }

    with lease:
        preflight = check_resource_preflight()
        stats["minimum_ram_gib"] = preflight["available_ram_gib"]
        stats["total_vram_mib"] = preflight["total_vram_mib"]
        stats["peak_gpu_used_mib"] = (
            preflight["total_vram_mib"] - preflight["free_vram_mib"]
        )

        resolved_source = resolve_source_video(source_video)
        working_path = ensure_working_copy(ffmpeg, ffprobe, resolved_source, working_copy)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        with tempfile.TemporaryDirectory(
            prefix=f".live_demo_{duration_seconds}s_", dir=output_path.parent
        ) as temp_name:
            work = Path(temp_name)
            source_audio = work / "source_podcast.mp3"
            trimmed_wav = work / "window.wav"
            script, timeline = load_podcast_readonly(podcast_id, source_audio)
            start_sample = choose_window_start(timeline, duration_seconds)
            clipped_script, clipped_timeline = trim_timeline_and_script(
                script, timeline, start_sample, duration_seconds
            )
            extract_audio_window(
                ffmpeg,
                source_audio,
                trimmed_wav,
                start_sample / SAMPLE_RATE,
                duration_seconds,
            )
            shots = build_shot_plan(duration_seconds, clipped_timeline)
            prepared_shots, sarah_refs = prepare_shot_clips(
                ffmpeg, shots, resolved_source, working_path, work
            )

            job_config = {
                "wav2lip_dir": str(WAV2LIP_DIR),
                "checkpoint_path": str(WAV2LIP_CHECKPOINT),
                "s3fd_path": str(S3FD_WEIGHTS),
                "ffmpeg": str(ffmpeg),
                "audio_path": str(trimmed_wav),
                "output_path": str(partial_path),
                "fps": FPS,
                "width": WIDTH,
                "height": HEIGHT,
                "frame_count": int(duration_seconds * FPS),
                "total_samples_24k": int(clipped_timeline["total_samples"]),
                "ffmpeg_threads": FFMPEG_THREADS,
                "batch_size": BATCH_SIZE,
                "timeline": clipped_timeline,
                "shots": prepared_shots,
                "sarah_refs": sarah_refs,
            }
            config_path = work / "job.json"
            config_path.write_text(json.dumps(job_config), encoding="utf-8")

            worker_env = os.environ.copy()
            worker_env.update(
                {
                    "HF_HUB_OFFLINE": "1",
                    "TRANSFORMERS_OFFLINE": "1",
                    "OMP_NUM_THREADS": "1",
                    "MKL_NUM_THREADS": "1",
                    "OPENBLAS_NUM_THREADS": "1",
                    "NUMEXPR_NUM_THREADS": "1",
                    "PYTORCH_CUDA_ALLOC_CONF": "max_split_size_mb:64",
                }
            )
            command = [
                str(WAV2LIP_PYTHON),
                str(WAV2LIP_WORKER),
                "--config",
                str(config_path),
            ]

            abort_reason = None
            started = time.monotonic()
            with tempfile.TemporaryFile(mode="w+t", encoding="utf-8") as worker_log:
                process = subprocess.Popen(
                    command,
                    cwd=ROOT,
                    env=worker_env,
                    stdin=subprocess.DEVNULL,
                    stdout=worker_log,
                    stderr=subprocess.STDOUT,
                    start_new_session=True,
                )
                next_gpu_sample = 0.0
                while process.poll() is None:
                    now = time.monotonic()
                    available = available_memory_gib()
                    if available is None:
                        abort_reason = "Could not read available system RAM; stopping safely."
                        break
                    stats["minimum_ram_gib"] = min(stats["minimum_ram_gib"], available)
                    if available < RAM_FLOOR_GIB:
                        abort_reason = f"Available RAM fell to {available:.2f} GiB (<3.5 GiB)."
                        break

                    if now >= next_gpu_sample:
                        try:
                            total_v, free_v = gpu_memory_mib()
                        except (OSError, ValueError, subprocess.SubprocessError) as error:
                            abort_reason = f"GPU telemetry failed ({error}); stopping safely."
                            break
                        stats["total_vram_mib"] = total_v
                        stats["peak_gpu_used_mib"] = max(
                            stats["peak_gpu_used_mib"], total_v - free_v
                        )
                        if free_v < RUNTIME_VRAM_FLOOR_MIB:
                            abort_reason = (
                                f"Free GPU VRAM fell to {free_v} MiB (<{RUNTIME_VRAM_FLOOR_MIB} MiB)."
                            )
                            break
                        next_gpu_sample = now + 0.5

                    stats["peak_group_rss_mib"] = max(
                        stats["peak_group_rss_mib"], process_tree_rss_mib(process.pid)
                    )
                    if now - started > timeout_seconds:
                        abort_reason = (
                            f"Run exceeded {timeout_seconds}s isolated timeout; stopping safely."
                        )
                        break
                    time.sleep(0.25)

                final_ram = available_memory_gib()
                if final_ram is not None:
                    stats["minimum_ram_gib"] = min(stats["minimum_ram_gib"], final_ram)
                try:
                    total_v, free_v = gpu_memory_mib()
                    stats["peak_gpu_used_mib"] = max(
                        stats["peak_gpu_used_mib"], total_v - free_v
                    )
                except (OSError, ValueError, subprocess.SubprocessError):
                    pass

                if abort_reason:
                    terminate_process_tree(process)
                return_code = process.wait()
                elapsed = time.monotonic() - started
                worker_log.seek(0)
                logs = worker_log.read()

            if abort_reason or return_code:
                partial_path.unlink(missing_ok=True)
                output_path.unlink(missing_ok=True)
                if logs:
                    print(logs.rstrip())
                raise RuntimeError(abort_reason or f"Worker failed with exit code {return_code}.")

            summary_line = next(
                (
                    line.partition("=")[2]
                    for line in reversed(logs.splitlines())
                    if line.startswith("LIVE_DEMO_WORKER_SUMMARY=")
                ),
                None,
            )
            worker_summary = json.loads(summary_line) if summary_line else {}

            partial_path.replace(output_path)

    probe_report = verify_rendered_mp4(ffprobe, output_path, duration_seconds)
    saved_frames = []
    if save_frames_dir is not None:
        saved_frames = [
            str(p)
            for p in _save_diagnostic_frames(
                ffmpeg, output_path, save_frames_dir, duration_seconds
            )
        ]

    return {
        "output_path": str(output_path),
        "duration_seconds": duration_seconds,
        "clip_start_seconds": round(start_sample / SAMPLE_RATE, 3),
        "render_seconds": round(elapsed, 3),
        "preflight": preflight,
        "minimum_ram_gib": round(stats["minimum_ram_gib"], 3),
        "peak_group_rss_mib": round(stats["peak_group_rss_mib"], 1),
        "peak_gpu_used_mib": int(stats["peak_gpu_used_mib"]),
        "total_vram_mib": int(stats["total_vram_mib"]),
        "ffprobe": probe_report,
        "worker_summary": worker_summary,
        "shots": [
            {
                "shot_type": s["shot_type"],
                "frames": [s["start_frame"], s["end_frame"]],
                "source_start_seconds": s["source_start_seconds"],
            }
            for s in shots
        ],
        "dialogue_lines": len(clipped_script["dialogue"]),
        "saved_frames": saved_frames,
    }
