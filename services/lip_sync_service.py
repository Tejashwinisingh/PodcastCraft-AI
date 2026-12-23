"""Guarded, local MuseTalk inference for isolated active-speaker clips."""
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import time
from uuid import uuid4

from backend import config
from services.resource_scheduler import available_memory_gib, available_vram_mib


class LipSyncService:
    ROOT = Path(__file__).resolve().parents[1]
    MUSE = ROOT / "models/lip_sync/MuseTalk"
    PYTHON = ROOT / ".venv-musetalk/bin/python"
    INITIAL_VRAM_FLOOR_MIB = 3072
    RUNTIME_VRAM_FLOOR_MIB = 1024
    TIMEOUT_SECONDS = 1800
    POLL_SECONDS = 0.5

    REQUIRED_ASSETS = (
        "models/musetalkV15/unet.pth",
        "models/musetalkV15/musetalk.json",
        "models/sd-vae/config.json",
        "models/sd-vae/diffusion_pytorch_model.bin",
        "models/whisper/config.json",
        "models/whisper/preprocessor_config.json",
        "models/whisper/pytorch_model.bin",
        "models/face-parse-bisent/79999_iter.pth",
        "models/face-parse-bisent/resnet18-5c106cde.pth",
        "models/dwpose/dw-ll_ucoco_384.pth",
    )

    @classmethod
    def check_assets(cls):
        missing = [str(cls.MUSE / path) for path in cls.REQUIRED_ASSETS
                   if not (cls.MUSE / path).is_file()]
        if not cls.PYTHON.is_file():
            missing.append(str(cls.PYTHON))
        if missing:
            raise RuntimeError(
                "Local MuseTalk is incomplete; no model download was attempted: "
                + ", ".join(missing)
            )
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            raise RuntimeError("FFmpeg is unavailable in the current Nix shell.")
        return Path(ffmpeg).resolve()

    @classmethod
    def _gpu_memory(cls):
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.total,memory.free",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=2, check=True,
        )
        rows = []
        for line in result.stdout.splitlines():
            if line.strip():
                total, free = (int(part.strip()) for part in line.split(",", 1))
                rows.append((total, free))
        if not rows:
            raise RuntimeError("NVIDIA VRAM telemetry returned no GPUs.")
        return max(rows, key=lambda pair: pair[1])

    @classmethod
    def preflight(cls):
        """Reject unsafe or incomplete conditions before loading model weights."""
        if not config.LOW_RESOURCE_MODE:
            raise RuntimeError("MuseTalk requires LOW_RESOURCE_MODE.")
        if (config.VIDEO_WIDTH, config.VIDEO_HEIGHT, config.VIDEO_FPS) != (854, 480, 15):
            raise RuntimeError("MuseTalk is limited to 854x480 at 15 FPS.")
        if config.FFMPEG_THREADS > 2 or config.VIDEO_BATCH_SIZE != 1:
            raise RuntimeError("MuseTalk requires <=2 FFmpeg threads and batch size 1.")
        if not cls.PYTHON.is_file():
            raise RuntimeError("The existing .venv-musetalk environment is unavailable.")
        available = available_memory_gib()
        if available is None or available < 3.5:
            raise RuntimeError(
                f"MuseTalk not started: {available!r} GiB available RAM; 3.5 GiB minimum."
            )
        try:
            total, free = cls._gpu_memory()
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            raise RuntimeError(
                f"MuseTalk not started: NVIDIA VRAM telemetry unavailable ({error})."
            ) from None
        if total < 3500 or free < cls.INITIAL_VRAM_FLOOR_MIB:
            raise RuntimeError(
                f"MuseTalk not started: {free} MiB free of {total} MiB; "
                f"at least {cls.INITIAL_VRAM_FLOOR_MIB} MiB free is required to load."
            )

    @classmethod
    def _check_runtime_budget(cls):
        available = available_memory_gib()
        if available is None or available < 3.5:
            raise RuntimeError(
                f"Stopping MuseTalk: available RAM is {available!r} GiB (<3.5 GiB)."
            )
        try:
            _, free = cls._gpu_memory()
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            raise RuntimeError(
                f"Stopping MuseTalk: GPU memory telemetry failed ({error})."
            ) from None
        if free < cls.RUNTIME_VRAM_FLOOR_MIB:
            raise RuntimeError(
                f"Stopping MuseTalk: only {free} MiB GPU VRAM remains "
                f"(<{cls.RUNTIME_VRAM_FLOOR_MIB} MiB)."
            )

    @staticmethod
    def _stop_process_group(process):
        if process.poll() is not None:
            return
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            return
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()

    @classmethod
    def generate_studio_segments(cls, hosts, output_dir):
        """Run one model process for both identities and their speech-only clips.

        `hosts` maps Alex/Sarah to a face still and a key->WAV map. MuseTalk's
        one loaded model then processes only actual speaker turns, batch size 1.
        """
        if not config.ENABLE_MUSETALK:
            raise RuntimeError("MuseTalk remains disabled unless explicitly opted in.")
        cls.check_assets()
        cls.preflight()
        output_dir = Path(output_dir).resolve()
        output_dir.mkdir(parents=True, exist_ok=True)
        run_id = uuid4().hex
        result_root = output_dir / "musetalk_work" / run_id
        result_root.mkdir(parents=True, exist_ok=True)
        avatar_root = result_root / "v15" / "avatars"
        inference = {}
        avatars = {}
        outputs = {}

        for speaker, item in hosts.items():
            if speaker not in ("Alex", "Sarah"):
                raise ValueError("Invalid MuseTalk speaker")
            still = Path(item["video_path"]).resolve()
            clips = item.get("clips")
            if not still.is_file() or not isinstance(clips, dict) or not clips:
                raise ValueError(f"Invalid active-speaker clips for {speaker}.")
            avatar = f"{speaker.lower()}_{run_id}"
            avatars[speaker] = avatar
            inference[avatar] = {
                "preparation": True,
                "bbox_shift": 5 if speaker == "Alex" else 0,
                "video_path": str(still),
                "audio_clips": {},
            }
            for clip_key, source in clips.items():
                if not clip_key.replace("_", "").isalnum():
                    raise ValueError("Invalid MuseTalk clip key")
                source = Path(source).resolve()
                if not source.is_file():
                    raise FileNotFoundError(source)
                inference[avatar]["audio_clips"][clip_key] = str(source)
                outputs[(speaker, clip_key)] = (
                    avatar_root / avatar / "vid_output" / f"{clip_key}.mp4"
                )

        config_path = output_dir / f"musetalk_inference_{run_id}.json"
        log_path = output_dir / f"musetalk_{run_id}.log"
        ffmpeg = shutil.which("ffmpeg")
        env = os.environ.copy()
        env.update({
            "HF_HUB_OFFLINE": "1",
            "TRANSFORMERS_OFFLINE": "1",
            "OMP_NUM_THREADS": str(min(2, config.CPU_THREADS)),
            "MKL_NUM_THREADS": str(min(2, config.CPU_THREADS)),
            "OPENBLAS_NUM_THREADS": str(min(2, config.CPU_THREADS)),
            "NUMEXPR_NUM_THREADS": str(min(2, config.CPU_THREADS)),
        })
        config_path.write_text(json.dumps(inference), encoding="utf-8")
        command = [
            str(cls.PYTHON), "-m", "scripts.realtime_inference",
            "--version", "v15",
            "--inference_config", str(config_path),
            "--result_dir", str(result_root),
            "--unet_model_path", "models/musetalkV15/unet.pth",
            "--unet_config", "models/musetalkV15/musetalk.json",
            "--whisper_dir", "models/whisper",
            "--ffmpeg_path", str(Path(ffmpeg).parent),
            "--bbox_shift", "0",
            "--batch_size", "1",
            "--fps", str(config.VIDEO_FPS),
            "--ffmpeg_threads", "2",
            "--output_vid_name", "active_speaker",
        ]
        try:
            with log_path.open("wb") as log:
                process = subprocess.Popen(
                    command, cwd=cls.MUSE, env=env,
                    stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                    start_new_session=True,
                )
                started = time.monotonic()
                try:
                    while process.poll() is None:
                        if time.monotonic() - started > cls.TIMEOUT_SECONDS:
                            raise TimeoutError("MuseTalk exceeded its 30-minute job limit.")
                        cls._check_runtime_budget()
                        time.sleep(cls.POLL_SECONDS)
                    if process.returncode:
                        with log_path.open("rb") as log_file:
                            log_tail = log_file.read()[-4000:].decode(
                                "utf-8", errors="replace"
                            )
                        raise RuntimeError(
                            f"MuseTalk exited with code {process.returncode}; "
                            f"last model output:\n{log_tail}"
                        )
                except BaseException:
                    cls._stop_process_group(process)
                    raise

            result = {}
            for key, generated in outputs.items():
                if not generated.is_file() or generated.stat().st_size == 0:
                    raise RuntimeError(f"MuseTalk output is missing: {generated.name}")
                target = output_dir / f"{key[0].lower()}_{key[1]}.mp4"
                shutil.copy2(generated, target)
                result[key] = target
            return result
        finally:
            config_path.unlink(missing_ok=True)
            shutil.rmtree(result_root, ignore_errors=True)

    @classmethod
    def generate(
        cls, speaker, video_path, audio_path, output_dir=None,
        cleanup_output=False,
    ):
        """Backward-compatible one-clip entry point for existing callers."""
        target_dir = Path(output_dir or (cls.ROOT / "outputs" / "lip_sync"))
        generated = cls.generate_studio_segments(
            {
                speaker: {
                    "video_path": video_path,
                    "clips": {"animated": audio_path},
                }
            },
            target_dir,
        )
        return str(generated[(speaker, "animated")])

