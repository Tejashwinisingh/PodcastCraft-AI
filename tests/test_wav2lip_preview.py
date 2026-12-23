"""Run an explicitly requested, resource-monitored five-second Wav2Lip preview.

This standalone script never starts application workers or downloads models.
It reads an existing podcast read-only, trims five seconds across a speaker
change, runs the opt-in local Wav2Lip-SD-GAN path at batch size 1 on cropped
faces individually for only the active speaker, and streams 854x480 @ 15 FPS
frames directly to FFmpeg.
"""
import argparse
import json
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


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

RAM_FLOOR_GIB = 3.5
VRAM_FLOOR_MIB = 1024
INITIAL_MODEL_VRAM_MIB = 1536
CLIP_SECONDS = 5
FPS = 15
FRAME_COUNT = CLIP_SECONDS * FPS
SAMPLE_RATE = 24000
CLIP_SAMPLES = CLIP_SECONDS * SAMPLE_RATE
FFMPEG_THREADS = 2
PREVIEW_TIMEOUT_SECONDS = 180
OUTPUT = ROOT / "outputs" / "safe_preview" / "wav2lip_talking_hosts_5s.mp4"


def _gpu_memory():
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


def _process_tree_rss_mib(root_pid):
    return sum(row[2] for row in _process_tree_snapshot(root_pid).values()) / 1024


def _terminate_test_process_group(process):
    """Stop the isolated worker and nested Wav2Lip/FFmpeg groups it started."""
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


def _readonly_podcast(podcast_id, audio_output):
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
            with audio_output.open("wb") as target:
                while chunk := media.read(1024 * 1024):
                    target.write(chunk)
        return json.loads(row["script"]), json.loads(row["timeline_json"])
    finally:
        connection.close()


def _make_preview_audio(source, output, start_seconds):
    command = [
        "ffmpeg",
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
        str(source),
        "-t",
        str(CLIP_SECONDS),
        "-af",
        f"aresample={SAMPLE_RATE},atrim=end_sample={CLIP_SAMPLES}",
        "-ac",
        "1",
        "-ar",
        str(SAMPLE_RATE),
        "-c:a",
        "pcm_s16le",
        str(output),
    ]
    subprocess.run(command, check=True, timeout=20)


def _trim_timeline_and_script(script, timeline, start_sample):
    segments = timeline.get("segments") or []
    dialogue = script.get("dialogue") or []
    if len(segments) != len(dialogue):
        raise ValueError("Podcast dialogue and audio timeline do not align.")
    if int(timeline.get("sample_rate", 0)) != SAMPLE_RATE:
        raise ValueError("Expected the existing 24 kHz podcast timeline.")

    end_sample = start_sample + CLIP_SAMPLES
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
        clipped = dict(segment)
        clipped["start_sample"] = left - start_sample
        clipped["end_sample"] = right - start_sample
        clipped.pop("visemes", None)
        clipped_segments.append(clipped)
        clipped_dialogue.append(dict(dialogue[index]))

    if not clipped_segments:
        raise ValueError("The selected five-second audio window has no dialogue.")

    clipped_script = dict(script)
    clipped_script["dialogue"] = clipped_dialogue
    clipped_timeline = {
        "sample_rate": SAMPLE_RATE,
        "total_samples": CLIP_SAMPLES,
        "duration": CLIP_SECONDS,
        "segments": clipped_segments,
    }
    return clipped_script, clipped_timeline


def _choose_clip_start(timeline):
    segments = timeline["segments"]
    total_samples = int(timeline["total_samples"])
    if total_samples < CLIP_SAMPLES:
        raise ValueError(
            "The source podcast is shorter than five seconds; refusing to pad or loop audio."
        )
    transition = next(
        (
            int(segments[index]["start_sample"])
            for index in range(1, len(segments))
            if segments[index]["speaker"] != segments[index - 1]["speaker"]
        ),
        0,
    )
    start = max(0, transition - int(1.5 * SAMPLE_RATE))
    return min(start, total_samples - CLIP_SAMPLES)


def _ffprobe(path):
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-count_frames",
            "-show_entries",
            "format=duration:stream=codec_type,width,height,duration,start_time,r_frame_rate,avg_frame_rate,nb_read_frames",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        timeout=10,
        check=True,
    )
    return json.loads(result.stdout)


def _probe_number(stream, key):
    value = stream.get(key)
    if value in (None, "N/A", ""):
        raise RuntimeError(f"ffprobe could not verify stream {key}.")
    return float(value)


def _render_worker(podcast_id, output_path, work_root):
    from agents.host_director_agent import HostDirectorAgent
    from backend import config
    from services.environment_service import EnvironmentService
    from services.intelligent_video_renderer import IntelligentVideoRenderer
    from services.presentation_planner import analyze, plan
    from services.wav2lip_studio_service import Wav2LipStudioService

    if (
        not config.LOW_RESOURCE_MODE
        or config.VIDEO_WIDTH != 854
        or config.VIDEO_HEIGHT != 480
        or config.VIDEO_FPS != FPS
        or config.FFMPEG_THREADS > FFMPEG_THREADS
        or config.VIDEO_BATCH_SIZE != 1
        or config.ENABLE_MUSETALK
        or not config.ENABLE_WAV2LIP
    ):
        raise RuntimeError(
            "Wav2Lip preview requires opt-in ENABLE_WAV2LIP, MuseTalk disabled, "
            "and low-resource 854x480/15 FPS with batch size 1 and <=2 FFmpeg threads."
        )

    output_path = Path(output_path)
    partial_path = output_path.with_name(output_path.stem + ".partial.mp4")
    if output_path.exists() or partial_path.exists():
        raise FileExistsError(
            "Refusing to overwrite an existing preview or partial video."
        )

    with tempfile.TemporaryDirectory(prefix="worker_", dir=work_root) as temp_name:
        temp = Path(temp_name)
        original_audio = temp / "existing_podcast.mp3"
        audio = temp / "five_seconds.wav"
        script, timeline = _readonly_podcast(podcast_id, original_audio)
        start_sample = _choose_clip_start(timeline)
        clipped_script, clipped_timeline = _trim_timeline_and_script(
            script, timeline, start_sample
        )
        _make_preview_audio(original_audio, audio, start_sample / SAMPLE_RATE)
        audio_probe = _ffprobe(audio)
        trimmed_audio_duration = float(audio_probe["format"]["duration"])
        if abs(trimmed_audio_duration - CLIP_SECONDS) > 1 / SAMPLE_RATE:
            raise ValueError(
                f"Source audio did not provide five seconds at the selected offset "
                f"(trimmed duration {trimmed_audio_duration:.3f}s); refusing to pad."
            )

        analysis = analyze(clipped_script, "podcast")
        environment = EnvironmentService.configure(analysis)
        hosts = HostDirectorAgent().run(clipped_script, environment)
        visual_plan = plan(clipped_script, analysis)
        scenes = visual_plan["scenes"]
        if len(scenes) != len(clipped_timeline["segments"]):
            raise ValueError("Trimmed scene and timeline counts do not match.")
        for index, segment in enumerate(clipped_timeline["segments"]):
            if scenes[index]["speaker"] != segment["speaker"]:
                raise ValueError("Trimmed scene and timeline speakers do not match.")
            scenes[index]["segment_id"] = index

        integrated = (
            hosts["voice_mode"] == "dual"
            and environment["environment"]
            in {"professional_studio", "technology_studio", "research_studio"}
        )
        if not integrated:
            raise RuntimeError(
                "The selected five-second podcast window must use the dual-host studio."
            )
        studio_image = ROOT / "assets" / "studio" / "podcast_studio.webp"
        if not studio_image.is_file():
            raise FileNotFoundError("Existing integrated podcast studio asset is missing.")

        started = time.monotonic()
        studio_animation = Wav2LipStudioService.generate(
            audio, clipped_timeline, hosts["hosts"], temp / "studio_animation"
        )
        renderer = IntelligentVideoRenderer()
        renderer.run(
            plan={
                "scenes": scenes,
                "studio_animation": studio_animation,
                "studio_image": str(studio_image),
            },
            environment=environment,
            hosts=hosts,
            timeline=clipped_timeline,
            audio_path=audio,
            output_path=output_path,
        )
        render_seconds = time.monotonic() - started

        probe = _ffprobe(output_path)
        video = next(
            (stream for stream in probe["streams"] if stream["codec_type"] == "video"),
            None,
        )
        audio_stream = next(
            (stream for stream in probe["streams"] if stream["codec_type"] == "audio"),
            None,
        )
        if video is None or audio_stream is None:
            raise RuntimeError("Preview must contain video and audio streams.")
        if (video["width"], video["height"]) != (854, 480):
            raise RuntimeError("ffprobe reported an unexpected video resolution.")
        if (
            video["r_frame_rate"] != "15/1"
            or video["avg_frame_rate"] != "15/1"
            or int(video["nb_read_frames"]) != FRAME_COUNT
        ):
            raise RuntimeError("ffprobe did not verify exactly 75 frames at 15 FPS.")
        container_duration = float(probe["format"]["duration"])
        video_duration = _probe_number(video, "duration")
        if abs(video_duration - CLIP_SECONDS) > 0.01:
            raise RuntimeError(
                f"ffprobe reported {video_duration:.3f}s of video instead of 5.000s."
            )
        audio_duration = _probe_number(audio_stream, "duration")
        video_start = _probe_number(video, "start_time")
        audio_start = _probe_number(audio_stream, "start_time")
        av_duration_delta = abs(video_duration - audio_duration)
        av_start_delta = abs(video_start - audio_start)
        if av_duration_delta > 0.1 or av_start_delta > 0.1:
            raise RuntimeError(
                "ffprobe found audio/video timing mismatch: "
                f"duration delta={av_duration_delta:.3f}s, "
                f"start delta={av_start_delta:.3f}s."
            )

        animated_counts = {
            speaker: info.get("animated_frames", 0)
            for speaker, info in studio_animation["hosts"].items()
        }
        return {
            "render_seconds": round(render_seconds, 3),
            "worker_peak_rss_mib": round(
                resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1
            ),
            "resolution": f"{video['width']}x{video['height']}",
            "frame_rate": video["r_frame_rate"],
            "frames": int(video["nb_read_frames"]),
            "audio_stream": True,
            "audio_duration_seconds": audio_duration,
            "av_sync_delta_seconds": max(av_duration_delta, av_start_delta),
            "duration_seconds": video_duration,
            "container_duration_seconds": container_duration,
            "face_animation": (
                "Wav2Lip-SD-GAN active-speaker cropped frames "
                f"({animated_counts}); listening host uses original static studio photo."
            ),
            "projector_visible": bool(scenes),
            "projector_animation": any(
                scene.get("visual_type") == "solar_system" for scene in scenes
            ),
            "clip_start_seconds": round(start_sample / SAMPLE_RATE, 3),
        }


def _parent_run(args):
    from backend import config
    from services.resource_scheduler import (
        acquire_resource_slot,
        available_memory_gib,
    )

    if not args.podcast_id:
        raise ValueError("Pass --podcast-id for an existing completed podcast.")
    if config.MIN_AVAILABLE_MEMORY_GIB < RAM_FLOOR_GIB:
        raise RuntimeError(
            "Configured RAM floor is below the 3.5 GiB preview safety floor."
        )
    if config.MIN_FREE_VRAM_MIB < VRAM_FLOOR_MIB:
        raise RuntimeError(
            "Configured VRAM floor is below the 1024 MiB preview safety floor."
        )
    partial_output = OUTPUT.with_name(OUTPUT.stem + ".partial.mp4")
    if OUTPUT.exists() or partial_output.exists():
        raise FileExistsError(
            f"Refusing to overwrite an existing preview or partial video: {OUTPUT}"
        )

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
        initial_ram = available_memory_gib()
        if initial_ram is None or initial_ram < RAM_FLOOR_GIB:
            raise RuntimeError("Available RAM is below the 3.5 GiB preview floor.")
        try:
            initial_total, initial_free = _gpu_memory()
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            raise RuntimeError(f"Could not verify free GPU VRAM: {error}") from None
        if initial_free < INITIAL_MODEL_VRAM_MIB:
            raise RuntimeError(
                f"Only {initial_free} MiB GPU VRAM is free; "
                f"{INITIAL_MODEL_VRAM_MIB} MiB is required before loading Wav2Lip."
            )
        stats["minimum_ram_gib"] = initial_ram
        stats["total_vram_mib"] = initial_total
        stats["peak_gpu_used_mib"] = initial_total - initial_free

        worker_env = os.environ.copy()
        worker_env.update(
            {
                "LOW_RESOURCE_MODE": "true",
                "VIDEO_WIDTH": "854",
                "VIDEO_HEIGHT": "480",
                "VIDEO_FPS": "15",
                "FFMPEG_THREADS": "2",
                "VIDEO_BATCH_SIZE": "1",
                "ENABLE_MUSETALK": "false",
                "ENABLE_WAV2LIP": "true",
                "HF_HUB_OFFLINE": "1",
                "TRANSFORMERS_OFFLINE": "1",
            }
        )
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        work_root = Path(
            tempfile.mkdtemp(prefix=".wav2lip_talking_hosts_5s_work_", dir=OUTPUT.parent)
        )
        command = [
            sys.executable,
            str(Path(__file__).resolve()),
            "--internal-render-worker",
            "--podcast-id",
            args.podcast_id,
            "--output",
            str(OUTPUT),
            "--work-root",
            str(work_root),
            "--wav2lip",
        ]
        abort_reason = None
        with tempfile.TemporaryFile(mode="w+t", encoding="utf-8") as worker_log:
            process = subprocess.Popen(
                command,
                cwd=ROOT,
                env=worker_env,
                stdout=worker_log,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            started = time.monotonic()
            next_gpu_sample = 0.0
            while process.poll() is None:
                now = time.monotonic()
                available = available_memory_gib()
                if available is None:
                    abort_reason = (
                        "Could not read available system RAM; stopping safely."
                    )
                    break
                stats["minimum_ram_gib"] = (
                    available
                    if stats["minimum_ram_gib"] is None
                    else min(stats["minimum_ram_gib"], available)
                )
                if available < RAM_FLOOR_GIB:
                    abort_reason = (
                        f"Available RAM fell to {available:.2f} GiB (<3.5 GiB)."
                    )
                    break

                if now >= next_gpu_sample:
                    try:
                        total, free = _gpu_memory()
                    except (OSError, ValueError, subprocess.SubprocessError) as error:
                        abort_reason = (
                            f"GPU memory monitoring failed; stopping safely ({error})."
                        )
                        break
                    stats["total_vram_mib"] = total
                    stats["peak_gpu_used_mib"] = max(
                        stats["peak_gpu_used_mib"], total - free
                    )
                    if free < VRAM_FLOOR_MIB:
                        abort_reason = (
                            f"Free GPU VRAM fell to {free} MiB (<1024 MiB)."
                        )
                        break
                    next_gpu_sample = now + 1.0

                stats["peak_group_rss_mib"] = max(
                    stats["peak_group_rss_mib"], _process_tree_rss_mib(process.pid)
                )
                if now - started > PREVIEW_TIMEOUT_SECONDS:
                    abort_reason = (
                        f"Preview exceeded the {PREVIEW_TIMEOUT_SECONDS}s isolated timeout; "
                        "approval is required before increasing it."
                    )
                    break
                time.sleep(0.25)

            final_ram = available_memory_gib()
            if final_ram is None:
                abort_reason = abort_reason or "Could not read final available RAM."
            else:
                stats["minimum_ram_gib"] = min(stats["minimum_ram_gib"], final_ram)
                if final_ram < RAM_FLOOR_GIB:
                    abort_reason = abort_reason or (
                        f"Available RAM fell to {final_ram:.2f} GiB (<3.5 GiB)."
                    )
            try:
                final_total, final_free = _gpu_memory()
                stats["total_vram_mib"] = final_total
                stats["peak_gpu_used_mib"] = max(
                    stats["peak_gpu_used_mib"], final_total - final_free
                )
                if final_free < VRAM_FLOOR_MIB:
                    abort_reason = abort_reason or (
                        f"Free GPU VRAM fell to {final_free} MiB (<1024 MiB)."
                    )
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                abort_reason = abort_reason or f"Final GPU monitoring failed: {error}."

            if abort_reason:
                _terminate_test_process_group(process)
            return_code = process.wait()
            stats["peak_group_rss_mib"] = max(
                stats["peak_group_rss_mib"], _process_tree_rss_mib(process.pid)
            )
            worker_log.seek(0)
            logs = worker_log.read()
        shutil.rmtree(work_root, ignore_errors=True)

    if abort_reason or return_code:
        OUTPUT.unlink(missing_ok=True)
        OUTPUT.with_name(OUTPUT.stem + ".partial.mp4").unlink(missing_ok=True)
        if logs:
            print(logs.rstrip())
        raise RuntimeError(
            abort_reason or "Preview worker failed; see worker output above."
        )

    result_line = next(
        (
            line.partition("=")[2]
            for line in reversed(logs.splitlines())
            if line.startswith("WAV2LIP_DIAGNOSTIC_RESULT=")
        ),
        None,
    )
    if result_line is None:
        OUTPUT.unlink(missing_ok=True)
        raise RuntimeError("Preview worker did not return its verification report.")
    report = json.loads(result_line)
    print(f"Diagnostic saved: {OUTPUT}")
    frame_dir = OUTPUT.with_name(OUTPUT.stem + "_frames")
    if frame_dir.exists():
        raise FileExistsError(f"Refusing to overwrite diagnostic frames: {frame_dir}")
    frame_dir.mkdir(parents=True)
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-hide_banner",
            "-loglevel",
            "error",
            "-threads",
            str(FFMPEG_THREADS),
            "-filter_threads",
            str(FFMPEG_THREADS),
            "-i",
            str(OUTPUT),
            "-vf",
            "select=eq(n\\,0)+eq(n\\,15)+eq(n\\,30)+eq(n\\,45)+eq(n\\,60)",
            "-vsync",
            "0",
            str(frame_dir / "frame_%02d.png"),
        ],
        check=True,
        timeout=10,
    )
    print(f"Five comparison samples (0-4s): {frame_dir}")
    from PIL import Image, ImageChops, ImageStat

    mouth_boxes = {
        "Alex": (325, 215, 95, 50),
        "Sarah": (900, 245, 90, 40),
    }
    for speaker, (x, y, w, h) in mouth_boxes.items():
        samples = []
        for frame_path in sorted(frame_dir.glob("frame_*.png")):
            with Image.open(frame_path) as frame:
                left = round(x * 854 / 1280)
                top = round(y * 480 / 720)
                width = round(w * 854 / 1280)
                height = round(h * 480 / 720)
                samples.append(
                    frame.convert("RGB").crop((left, top, left + width, top + height))
                )
        differences = [
            sum(ImageStat.Stat(ImageChops.difference(a, b)).mean) / 3
            for a, b in zip(samples, samples[1:])
        ]
        average = sum(differences) / len(differences) if differences else 0.0
        print(
            f"{speaker} mouth-region pixel change (diagnostic only, "
            f"not a lip-sync pass): {average:.3f}/255"
        )
    print(f"Rendering time: {report['render_seconds']:.3f}s")
    peak_memory = max(stats["peak_group_rss_mib"], report["worker_peak_rss_mib"])
    print(
        f"Peak process memory: {peak_memory:.1f} MiB "
        "(worker tree RSS sampled during inference and render)"
    )
    print(f"Minimum available system RAM: {stats['minimum_ram_gib']:.2f} GiB")
    print(
        f"Peak GPU memory usage: {stats['peak_gpu_used_mib']} MiB / "
        f"{stats['total_vram_mib']} MiB"
    )
    print(
        f"ffprobe: {report['resolution']}, {report['frame_rate']}, "
        f"{report['frames']} frames, {report['duration_seconds']:.3f}s, "
        f"audio={report['audio_stream']}"
    )
    print(f"Container duration (ffprobe): {report['container_duration_seconds']:.3f}s")
    print(f"Audio duration (ffprobe): {report['audio_duration_seconds']:.3f}s")
    print(f"Audio/video timing delta: {report['av_sync_delta_seconds']:.3f}s")
    print(f"Face animation: {report['face_animation']}")
    print(
        "Visual review is required; frame counts and pixel change do not prove natural lip sync."
    )
    print(
        f"Projector visible: {report['projector_visible']}; "
        f"time-animated projector: {report['projector_animation']}"
    )
    print(f"Audio window starts at: {report['clip_start_seconds']:.3f}s")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--podcast-id")
    parser.add_argument(
        "--wav2lip",
        action="store_true",
        required=True,
        help="Explicitly opt in to guarded Wav2Lip inference for this five-second preview.",
    )
    parser.add_argument(
        "--internal-render-worker", action="store_true", help=argparse.SUPPRESS
    )
    parser.add_argument("--output", default=str(OUTPUT), help=argparse.SUPPRESS)
    parser.add_argument("--work-root", default=None, help=argparse.SUPPRESS)
    args = parser.parse_args()

    if args.internal_render_worker:
        try:
            if not args.work_root:
                raise ValueError("Isolated diagnostic work directory is required.")
            report = _render_worker(args.podcast_id, args.output, args.work_root)
            print("WAV2LIP_DIAGNOSTIC_RESULT=" + json.dumps(report), flush=True)
            return 0
        except Exception as error:
            print(
                f"WAV2LIP_DIAGNOSTIC_ERROR={type(error).__name__}: {error}",
                flush=True,
            )
            return 1
    try:
        _parent_run(args)
        return 0
    except Exception as error:
        print(f"Wav2Lip diagnostic aborted: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
