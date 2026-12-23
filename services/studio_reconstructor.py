import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "outputs/shared_studio"

AVATARS = (
    ROOT / "models/lip_sync/MuseTalk"
    / "results/v15/avatars"
)

with open(OUTPUT / "crop_metadata.json") as f:
    metadata = json.load(f)

fps = metadata["fps"]
start = metadata["start_frame"] / fps
duration = metadata["total_frames"] / fps

alex = (
    AVATARS / "studio_alex"
    / "vid_output/alex_corrected.mp4"
)

sarah = (
    AVATARS / "studio_sarah"
    / "vid_output/sarah_corrected.mp4"
)

studio = OUTPUT / "studio_input.mp4"
audio = OUTPUT / "conversation.wav"
final = OUTPUT / "speaker_aware_podcast.mp4"

for path in (alex, sarah, studio, audio):
    if not path.is_file():
        raise FileNotFoundError(path)

def probe_video(path):
    result = subprocess.run([
        "ffprobe", "-v", "error",
        "-select_streams", "v:0",
        "-count_frames",
        "-show_entries",
        "stream=width,height,nb_read_frames",
        "-of", "json", str(path)
    ], capture_output=True, text=True, check=True)

    return json.loads(result.stdout)["streams"][0]

ax1, ay1, ax2, ay2 = metadata["regions"]["1"]
sx1, sy1, sx2, sy2 = metadata["regions"]["2"]

aw, ah = ax2-ax1, ay2-ay1
sw, sh = sx2-sx1, sy2-sy1

for path, w, h in (
    (alex, aw, ah),
    (sarah, sw, sh)
):
    info = probe_video(path)

    if (info["width"], info["height"]) != (w, h):
        raise RuntimeError(f"Unexpected dimensions: {path}")

    if int(info["nb_read_frames"]) != metadata["total_frames"]:
        raise RuntimeError(f"Frame count mismatch: {path}")

filters = (
    "[0:v]setpts=PTS-STARTPTS[base];"
    "[1:v]setpts=PTS-STARTPTS[a];"
    "[2:v]setpts=PTS-STARTPTS[s];"
    f"[base][a]overlay={ax1}:{ay1}:shortest=1:format=yuv444:enable='lt(t,4)'[v1];"
    f"[v1][s]overlay={sx1}:{sy1}:shortest=1:format=yuv444[v]"
)

command = [
    "ffmpeg", "-y",
    "-ss", str(start),
    "-i", str(studio),
    "-i", str(alex),
    "-i", str(sarah),
    "-i", str(audio),
    "-filter_complex", filters,
    "-map", "[v]",
    "-map", "3:a:0",
    "-t", str(duration),
    "-r", str(fps),
    "-c:v", "libx264",
    "-preset", "fast",
    "-crf", "18",
    "-pix_fmt", "yuv420p",
    "-c:a", "aac",
    "-b:a", "192k",
    "-movflags", "+faststart",
    str(final)
]

print("Reconstructing shared studio...")
print("Duration:", duration)
print("Alex region:", metadata["regions"]["1"])
print("Sarah region:", metadata["regions"]["2"])

subprocess.run(command, check=True)

print("Studio reconstruction completed")
print("Final video:", final)
