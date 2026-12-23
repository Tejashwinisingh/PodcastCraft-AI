import sys
from pathlib import Path

from loguru import logger


LOG_DIR = Path("logs")

LOG_DIR.mkdir(
    parents=True,
    exist_ok=True
)

logger.remove()

# Terminal logging
logger.add(
    sys.stderr,
    level="INFO",
    format=(
        "{time:YYYY-MM-DD HH:mm:ss} | "
        "{level} | {message}"
    )
)

# Persistent structured logging
logger.add(
    str(LOG_DIR / "audit.jsonl"),
    level="INFO",
    rotation="10 MB",
    retention="7 days",
    serialize=True,
    enqueue=True,
    backtrace=False,
    diagnose=False
)


def log_event(
    agent,
    event,
    status,
    document_id=None,
    **details
):

    event_logger = logger.bind(
        agent=agent,
        event=event,
        status=status,
        document_id=document_id,
        **details
    )

    if status == "FAILED":
        level = "ERROR"

    elif status == "REVIEW_REQUIRED":
        level = "WARNING"

    else:
        level = "INFO"

    event_logger.log(
        level,
        f"{agent} | {event} | {status}"
    )