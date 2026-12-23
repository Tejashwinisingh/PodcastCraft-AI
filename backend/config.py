import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")

PROJECT_NAME = os.getenv("PROJECT_NAME", "PodcastCraft AI")

# Laptop-safe resource limits. These are read by the workers and renderer,
# rather than being launch-only hints.
LOW_RESOURCE_MODE = os.getenv("LOW_RESOURCE_MODE", "true").lower() in {
    "1", "true", "yes", "on"
}
MAX_CONCURRENT_JOBS = max(1, int(os.getenv("MAX_CONCURRENT_JOBS", "1")))
FACT_CHECK_WORKERS = max(1, int(os.getenv("FACT_CHECK_WORKERS", "1")))
CPU_THREADS = max(1, int(os.getenv("CPU_THREADS", "4")))
FFMPEG_THREADS = max(1, int(os.getenv("FFMPEG_THREADS", "2")))
VIDEO_BATCH_SIZE = max(1, int(os.getenv("VIDEO_BATCH_SIZE", "1")))
MIN_AVAILABLE_MEMORY_GIB = max(
    1.0, float(os.getenv("MIN_AVAILABLE_MEMORY_GIB", "3.5"))
)
MIN_FREE_VRAM_MIB = max(256, int(os.getenv("MIN_FREE_VRAM_MIB", "1024")))
VIDEO_WIDTH = int(os.getenv("VIDEO_WIDTH", "854" if LOW_RESOURCE_MODE else "1280"))
VIDEO_HEIGHT = int(os.getenv("VIDEO_HEIGHT", "480" if LOW_RESOURCE_MODE else "720"))
VIDEO_FPS = int(os.getenv("VIDEO_FPS", "15" if LOW_RESOURCE_MODE else "24"))
ENABLE_MUSETALK = os.getenv("ENABLE_MUSETALK", "false").lower() in {
    "1", "true", "yes", "on"
}
ENABLE_WAV2LIP = os.getenv("ENABLE_WAV2LIP", "false").lower() in {
    "1", "true", "yes", "on"
}
if LOW_RESOURCE_MODE:
    for variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[variable] = str(CPU_THREADS)

# LLM Provider
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "ollama").lower()

# Gemini Configuration
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

GEMINI_MODEL = os.getenv(
    "GEMINI_MODEL",
    "gemini-3.5-flash-lite"
)

GEMINI_VERIFICATION_MODEL = os.getenv(
    "GEMINI_VERIFICATION_MODEL",
    "gemini-3.5-flash"
)

# Ollama Configuration
# 127.0.0.1 avoids slow IPv6 (::1) resolution of "localhost".
OLLAMA_BASE_URL = os.getenv(
    "OLLAMA_BASE_URL",
    "http://127.0.0.1:11434"
)

OLLAMA_LLM_MODEL = os.getenv(
    "LLM_MODEL",
    "qwen2.5:3b"
)

OLLAMA_VERIFICATION_MODEL = os.getenv(
    "VERIFICATION_MODEL",
    "qwen2.5:7b"
)

# Active Model Selection
if LLM_PROVIDER == "gemini":
    LLM_MODEL = GEMINI_MODEL
    VERIFICATION_MODEL = GEMINI_VERIFICATION_MODEL

elif LLM_PROVIDER == "ollama":
    LLM_MODEL = OLLAMA_LLM_MODEL
    VERIFICATION_MODEL = OLLAMA_VERIFICATION_MODEL

else:
    raise ValueError(
        f"Unsupported LLM provider: {LLM_PROVIDER}"
    )

# RAG Configuration
EMBEDDING_MODEL = os.getenv(
    "EMBEDDING_MODEL",
    "nomic-embed-text"
)

# Resolved against the project root, not the launch directory,
# so Qdrant data is found no matter where the server is started.
_qdrant_path = Path(os.getenv("QDRANT_PATH", "data/qdrant"))

QDRANT_PATH = str(
    _qdrant_path
    if _qdrant_path.is_absolute()
    else BASE_DIR / _qdrant_path
)

# Request limits
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "10"))
MAX_DURATION_MINUTES = int(os.getenv("MAX_DURATION_MINUTES", "30"))
MAX_PROMPT_CHARS = int(os.getenv("MAX_PROMPT_CHARS", "2000"))

# Orchestration
# Total fact-check passes before an n8n run goes to human review.
MAX_FACT_CHECK_ATTEMPTS = int(os.getenv("MAX_FACT_CHECK_ATTEMPTS", "2"))

# Shared secret for n8n-only endpoints (/agents/*, /documents/register).
# Send it as the X-API-Key header. Unset = open (local development only).
INTERNAL_API_KEY = os.getenv("INTERNAL_API_KEY")


def validate_config():
    """Return a list of configuration problems (empty = valid)."""

    problems = []

    if LLM_PROVIDER == "gemini" and not GEMINI_API_KEY:
        problems.append(
            "LLM_PROVIDER=gemini but GEMINI_API_KEY is not set."
        )

    if MAX_FACT_CHECK_ATTEMPTS < 1:
        problems.append("MAX_FACT_CHECK_ATTEMPTS must be at least 1.")

    if MAX_DURATION_MINUTES < 1:
        problems.append("MAX_DURATION_MINUTES must be at least 1.")

    return problems
