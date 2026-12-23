"""Stage 2: Lightweight two-second moving-studio Wav2Lip diagnostic."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.live_podcast_demo_service import (  # noqa: E402
    DEFAULT_PODCAST_ID,
    DEFAULT_SOURCE_VIDEO,
    run_live_demo_pipeline,
)

OUTPUT = ROOT / "outputs" / "live_podcast_demo" / "diagnostic_2s.mp4"
FRAMES_DIR = ROOT / "outputs" / "live_podcast_demo" / "diagnostic_2s_frames"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--podcast-id", default=DEFAULT_PODCAST_ID)
    parser.add_argument("--source-video", default=str(DEFAULT_SOURCE_VIDEO))
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    report = run_live_demo_pipeline(
        duration_seconds=2,
        output_path=OUTPUT,
        podcast_id=args.podcast_id,
        source_video=args.source_video,
        timeout_seconds=180,
        overwrite=args.overwrite,
        save_frames_dir=FRAMES_DIR,
    )
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"Stage 2 diagnostic aborted: {error}", file=sys.stderr)
        raise SystemExit(1)
