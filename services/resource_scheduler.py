"""Cross-process admission control for memory and accelerator heavy jobs."""
import fcntl
import gc
import subprocess
from pathlib import Path
from functools import wraps

from backend import config


class ResourceUnavailableError(RuntimeError):
    pass


class ResourceSlot:
    def __init__(self, lock_file):
        self.lock_file = lock_file

    def release(self):
        if self.lock_file is None:
            return
        lock_file, self.lock_file = self.lock_file, None
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
        lock_file.close()
        gc.collect()
        # Return freed Python/native heap pages on glibc without requiring it.
        try:
            import ctypes
            ctypes.CDLL("libc.so.6").malloc_trim(0)
        except (OSError, AttributeError):
            pass

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.release()


def available_memory_gib():
    """Read Linux MemAvailable without importing a monitoring dependency."""
    try:
        with open("/proc/meminfo", encoding="ascii") as meminfo:
            for line in meminfo:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) / (1024 * 1024)
    except (OSError, ValueError, IndexError):
        return None
    return None


def available_vram_mib():
    """Return free NVIDIA VRAM in MiB, or None when telemetry is unavailable."""
    try:
        result = subprocess.run(
            [
                "nvidia-smi", "--query-gpu=memory.free",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=2,
            check=True,
        )
        values = [int(line.strip()) for line in result.stdout.splitlines() if line.strip()]
        return max(values) if values else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def acquire_resource_slot(require_gpu=False):
    """Return a lease or None; callers leave the job queued when denied."""
    available = available_memory_gib()
    if available is not None and available < config.MIN_AVAILABLE_MEMORY_GIB:
        return None, (
            f"Waiting for memory: {available:.1f} GiB available; "
            f"{config.MIN_AVAILABLE_MEMORY_GIB:.1f} GiB required."
        )
    if require_gpu:
        vram = available_vram_mib()
        if vram is None:
            return None, "Waiting for NVIDIA VRAM telemetry before GPU-backed generation."
        if vram < config.MIN_FREE_VRAM_MIB:
            return None, (
                f"Waiting for GPU memory: {vram} MiB free; "
                f"{config.MIN_FREE_VRAM_MIB} MiB required."
            )

    root = Path(__file__).resolve().parents[1]
    lock_dir = root / "data" / "resource_operation_slots"
    lock_dir.mkdir(parents=True, exist_ok=True)
    lock_file = None
    for index in range(config.MAX_CONCURRENT_JOBS):
        candidate = (lock_dir / f"slot-{index}.lock").open("a")
        try:
            fcntl.flock(candidate.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            lock_file = candidate
            break
        except BlockingIOError:
            candidate.close()
    if lock_file is None:
        return None, "Waiting for another resource-intensive operation to finish."

    available_after_lock = available_memory_gib()
    if (available_after_lock is not None
            and available_after_lock < config.MIN_AVAILABLE_MEMORY_GIB):
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
        lock_file.close()
        return None, (
            f"Waiting for memory: {available_after_lock:.1f} GiB available; "
            f"{config.MIN_AVAILABLE_MEMORY_GIB:.1f} GiB required."
        )
    if require_gpu:
        vram = available_vram_mib()
        if vram is None or vram < config.MIN_FREE_VRAM_MIB:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
            lock_file.close()
            if vram is None:
                return None, "Waiting for NVIDIA VRAM telemetry before GPU-backed generation."
            return None, (
                f"Waiting for GPU memory: {vram} MiB free; "
                f"{config.MIN_FREE_VRAM_MIB} MiB required."
            )
    return ResourceSlot(lock_file), None


def resource_slot_required(require_gpu=False):
    """Guard synchronous generation APIs with the same worker-wide slot."""
    def decorate(function):
        @wraps(function)
        def wrapped(*args, **kwargs):
            lease, reason = acquire_resource_slot(require_gpu=require_gpu)
            if lease is None:
                raise ResourceUnavailableError(reason)
            with lease:
                return function(*args, **kwargs)
        return wrapped
    return decorate
