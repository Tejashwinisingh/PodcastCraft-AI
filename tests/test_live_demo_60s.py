"""Stage 4 & 5: 60-second moving-studio Wav2Lip live podcast demonstration."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.live_podcast_demo_service import (  # noqa: E402
    DEFAULT_PODCAST_ID,
    DEFAULT_SOURCE_VIDEO,
    run_live_demo_pipeline,
)

OUTPUT = ROOT / "outputs" / "live_podcast_demo" / "podcast_demo_60s.mp4"
FRAMES_DIR = ROOT / "outputs" / "live_podcast_demo" / "podcast_demo_60s_frames"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--podcast-id", default=DEFAULT_PODCAST_ID)
    parser.add_argument("--source-video", default=str(DEFAULT_SOURCE_VIDEO))
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--open", action="store_true", help="Open video with xdg-open after verification.")
    args = parser.parse_args()

    report = run_live_demo_pipeline(
        duration_seconds=60,
        output_path=OUTPUT,
        podcast_id=args.podcast_id,
        source_video=args.source_video,
        timeout_seconds=600,
        overwrite=args.overwrite,
        save_frames_dir=FRAMES_DIR,
    )
    print(json.dumps(report, indent=2))
    if args.open and shutil.which("xdg-open"):
        subprocess.Popen(["xdg-open", str(OUTPUT)], start_new_session=True)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"Stage 4 demo aborted: {error}", file=sys.stderr)
        raise SystemExit(1)
