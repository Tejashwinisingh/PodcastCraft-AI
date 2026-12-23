"""Guarded local Wav2Lip inference launcher for cropped active-speaker tracks."""
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import time
from uuid import uuid4

from backend import config
from services.resource_scheduler import available_memory_gib


class Wav2LipService:
    ROOT = Path(__file__).resolve().parents[1]
    WAV2LIP_DIR = ROOT / "models/lip_sync/Wav2Lip"
    PYTHON = ROOT / ".venv-video/bin/python"
    WORKER = ROOT / "services/wav2lip_worker.py"
    CHECKPOINT = WAV2LIP_DIR / "checkpoints/Wav2Lip-SD-GAN.pt"
    S3FD_WEIGHTS = WAV2LIP_DIR / "face_detection/detection/sfd/s3fd.pth"
    RAM_FLOOR_GIB = 3.5
    INITIAL_VRAM_FLOOR_MIB = 1536
    RUNTIME_VRAM_FLOOR_MIB = 1024
    TIMEOUT_SECONDS = 900
    POLL_SECONDS = 0.5

    REQUIRED_ASSETS = (
        "checkpoints/Wav2Lip-SD-GAN.pt",
        "face_detection/detection/sfd/s3fd.pth",
        "audio.py",
        "hparams.py",
    )

    @classmethod
    def check_assets(cls):
        missing = [
            str(cls.WAV2LIP_DIR / path)
            for path in cls.REQUIRED_ASSETS
            if not (cls.WAV2LIP_DIR / path).is_file()
        ]
        if not cls.PYTHON.is_file():
            missing.append(str(cls.PYTHON))
        if not cls.WORKER.is_file():
            missing.append(str(cls.WORKER))
        if missing:
            raise RuntimeError(
                "Local Wav2Lip installation is incomplete; no download was attempted: "
                + ", ".join(missing)
            )
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            raise RuntimeError("FFmpeg is unavailable in the current Nix shell.")
        return Path(ffmpeg).resolve()

    @classmethod
    def _gpu_memory(cls):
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
                total, free = (int(part.strip()) for part in line.split(",", 1))
                rows.append((total, free))
        if not rows:
            raise RuntimeError("NVIDIA VRAM telemetry returned no GPUs.")
        return max(rows, key=lambda pair: pair[1])

    @classmethod
    def preflight(cls):
        """Verify laptop RAM/VRAM safety bounds before spawning `.venv-video`."""
        if not config.LOW_RESOURCE_MODE:
            raise RuntimeError("Wav2Lip requires LOW_RESOURCE_MODE.")
        if (config.VIDEO_WIDTH, config.VIDEO_HEIGHT, config.VIDEO_FPS) != (854, 480, 15):
            raise RuntimeError("Wav2Lip is limited to 854x480 at 15 FPS.")
        if config.FFMPEG_THREADS > 2 or config.VIDEO_BATCH_SIZE != 1:
            raise RuntimeError("Wav2Lip requires <=2 FFmpeg threads and batch size 1.")
        if not cls.PYTHON.is_file():
            raise RuntimeError("The existing .venv-video environment is unavailable.")

        ram_floor = max(cls.RAM_FLOOR_GIB, config.MIN_AVAILABLE_MEMORY_GIB)
        available = available_memory_gib()
        if available is None or available < ram_floor:
            raise RuntimeError(
                f"Wav2Lip not started: {available!r} GiB available RAM; "
                f"{ram_floor:.1f} GiB minimum."
            )

        vram_floor = max(cls.INITIAL_VRAM_FLOOR_MIB, config.MIN_FREE_VRAM_MIB)
        try:
            total, free = cls._gpu_memory()
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            raise RuntimeError(
                f"Wav2Lip not started: NVIDIA VRAM telemetry unavailable ({error})."
            ) from None
        if total < 3500 or free < vram_floor:
            raise RuntimeError(
                f"Wav2Lip not started: {free} MiB free of {total} MiB; "
                f"at least {vram_floor} MiB free is required to load."
            )

    @classmethod
    def _check_runtime_budget(cls):
        ram_floor = max(cls.RAM_FLOOR_GIB, config.MIN_AVAILABLE_MEMORY_GIB)
        available = available_memory_gib()
        if available is None or available < ram_floor:
            raise RuntimeError(
                f"Stopping Wav2Lip: available RAM is {available!r} GiB (<{ram_floor:.1f} GiB)."
            )

        vram_floor = max(cls.RUNTIME_VRAM_FLOOR_MIB, config.MIN_FREE_VRAM_MIB)
        try:
            _, free = cls._gpu_memory()
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            raise RuntimeError(
                f"Stopping Wav2Lip: GPU memory telemetry failed ({error})."
            ) from None
        if free < vram_floor:
            raise RuntimeError(
                f"Stopping Wav2Lip: only {free} MiB GPU VRAM remains (<{vram_floor} MiB)."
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
    def generate_studio_tracks(
        cls,
        *,
        audio_path,
        total_samples_24k,
        frame_count,
        speakers,
        work_dir,
    ):
        """Run one guarded `.venv-video` Wav2Lip process for active speakers."""
        if not config.ENABLE_WAV2LIP:
            raise RuntimeError("Wav2Lip remains disabled unless explicitly opted in.")
        ffmpeg = cls.check_assets()
        cls.preflight()

        work_dir = Path(work_dir).resolve()
        work_dir.mkdir(parents=True, exist_ok=True)
        run_id = uuid4().hex
        config_path = work_dir / f"wav2lip_job_{run_id}.json"
        log_path = work_dir / f"wav2lip_{run_id}.log"

        payload = {
            "wav2lip_dir": str(cls.WAV2LIP_DIR),
            "checkpoint_path": str(cls.CHECKPOINT),
            "s3fd_path": str(cls.S3FD_WEIGHTS),
            "audio_path": str(Path(audio_path).resolve()),
            "ffmpeg": str(ffmpeg),
            "fps": config.VIDEO_FPS,
            "frame_count": int(frame_count),
            "total_samples_24k": int(total_samples_24k),
            "ffmpeg_threads": min(2, config.FFMPEG_THREADS),
            "batch_size": 1,
            "speakers": speakers,
        }
        config_path.write_text(json.dumps(payload), encoding="utf-8")

        env = os.environ.copy()
        env.update(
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
        command = [str(cls.PYTHON), str(cls.WORKER), "--config", str(config_path)]

        try:
            with log_path.open("wb") as log:
                process = subprocess.Popen(
                    command,
                    cwd=cls.ROOT,
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    start_new_session=True,
                )
                started = time.monotonic()
                try:
                    while process.poll() is None:
                        if time.monotonic() - started > cls.TIMEOUT_SECONDS:
                            raise TimeoutError(
                                "Wav2Lip exceeded its 15-minute job limit."
                            )
                        cls._check_runtime_budget()
                        time.sleep(cls.POLL_SECONDS)
                    if process.returncode:
                        with log_path.open("rb") as log_file:
                            tail = log_file.read()[-4000:].decode(
                                "utf-8", errors="replace"
                            )
                        raise RuntimeError(
                            f"Wav2Lip exited with code {process.returncode}; "
                            f"last output:\n{tail}"
                        )
                except BaseException:
                    cls._stop_process_group(process)
                    raise

            for speaker, spec in speakers.items():
                output_path = Path(spec["output_path"])
                if not output_path.is_file() or output_path.stat().st_size == 0:
                    raise RuntimeError(
                        f"Wav2Lip output track is missing for {speaker}."
                    )

            log_text = log_path.read_text(encoding="utf-8", errors="replace")
            summary_line = next(
                (
                    line.partition("=")[2]
                    for line in reversed(log_text.splitlines())
                    if line.startswith("WAV2LIP_WORKER_SUMMARY=")
                ),
                None,
            )
            return json.loads(summary_line) if summary_line else {}
        finally:
            config_path.unlink(missing_ok=True)
