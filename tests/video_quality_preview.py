"""Create a 15-second production-path MuseTalk preview in an isolated DB.

Run inside the project Nix shell with:
    PYTHONPATH=. .venv/bin/python tests/video_quality_preview.py

The source podcast database is opened read-only. The generated preview is
stored separately under outputs/video_quality_preview/.
"""
import json
import sqlite3
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import services.database as database
from services.animated_video_service import AnimatedVideoService
from services.database import initialize_database, get_connection
from services.media_storage_service import MediaStorageService


ROOT = Path(__file__).resolve().parents[1]
PREVIEW_SECONDS = 15
SOURCE_PODCAST_ID = "7eefd22c-60c0-493a-8943-1c79342457cc"


def main():
    source_db = Path(database.DB_PATH).resolve()
    source_uri = f"file:{source_db.as_posix()}?mode=ro"
    source = sqlite3.connect(source_uri, uri=True)
    source.row_factory = sqlite3.Row
    try:
        row = source.execute(
            """
            SELECT p.id, p.title, p.document_name, p.script,
                   p.requested_duration, p.total_segments,
                   j.user_prompt, m.media_data, t.timeline_json
            FROM podcasts p
            JOIN podcast_media m ON m.podcast_id = p.id
            JOIN podcast_timelines t ON t.podcast_id = p.id
            LEFT JOIN jobs j ON j.id = p.job_id
            WHERE p.id = ? AND m.media_type = 'audio'
            """,
            (SOURCE_PODCAST_ID,),
        ).fetchone()
        if row is None:
            raise RuntimeError("Dual-speaker preview source not found")
        script = json.loads(row["script"])
        timeline = json.loads(row["timeline_json"])
        dialogue = script.get("dialogue", [])
        segments = timeline.get("segments", [])
        selected = []
        speaker_names = set()
        for item, segment in zip(dialogue, segments):
            if segment["start_sample"] >= PREVIEW_SECONDS * timeline["sample_rate"]:
                break
            selected.append((item, segment))
            speaker_names.add(item["speaker"])
            if speaker_names == {"Alex", "Sarah"} and segment["end_sample"] >= PREVIEW_SECONDS * timeline["sample_rate"]:
                break
        if speaker_names != {"Alex", "Sarah"}:
            raise RuntimeError("Preview interval does not contain both hosts")

        preview_samples = PREVIEW_SECONDS * timeline["sample_rate"]
        preview_script = {
            **script,
            "dialogue": [item for item, _segment in selected],
        }
        preview_segments = []
        for _item, segment in selected:
            clipped = dict(segment)
            clipped["end_sample"] = min(
                int(clipped["end_sample"]), preview_samples
            )
            if clipped["start_sample"] < clipped["end_sample"]:
                preview_segments.append(clipped)
        preview_timeline = {
            **timeline,
            "total_samples": preview_samples,
            "segments": preview_segments,
        }
        raw_audio = bytes(row["media_data"])
        prompt = row["user_prompt"] or "Studio: podcast"
    finally:
        source.close()

    with tempfile.TemporaryDirectory(prefix="video_quality_preview_") as temp:
        temp = Path(temp)
        full_audio = temp / "source.mp3"
        audio = temp / "preview.mp3"
        full_audio.write_bytes(raw_audio)
        subprocess.run(
            [
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-i", str(full_audio), "-t", str(PREVIEW_SECONDS),
                "-codec:a", "libmp3lame", "-b:a", "192k", str(audio),
            ],
            check=True,
        )

        original_db = database.DB_PATH
        database.DB_PATH = temp / "preview.db"
        initialize_database()
        podcast_id = str(uuid4())
        job_id = str(uuid4())
        now = datetime.now(timezone.utc).isoformat()
        try:
            with get_connection() as conn:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    """
                    INSERT INTO jobs (
                        id, document_name, file_path, user_prompt,
                        requested_duration, status, current_stage,
                        created_at, voice_mode
                    ) VALUES (?, ?, ?, ?, ?, 'COMPLETED', 'COMPLETED', ?, 'dual')
                    """,
                    (
                        job_id, row["document_name"], str(audio), prompt,
                        max(1, int(row["requested_duration"] or 1)), now,
                    ),
                )
                conn.execute(
                    """
                    INSERT INTO podcasts (
                        id, job_id, document_id, title, document_name,
                        script, audio_path, total_segments, status, created_at,
                        requested_duration
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'COMPLETED', ?, ?)
                    """,
                    (
                        podcast_id, job_id, podcast_id, script["title"],
                        row["document_name"],
                        json.dumps(preview_script, ensure_ascii=False),
                        str(audio), len(preview_segments), now,
                        max(1, int(row["requested_duration"] or 1)),
                    ),
                )
                conn.execute(
                    """
                    INSERT INTO podcast_timelines (
                        podcast_id, sample_rate, total_samples, timeline_json
                    ) VALUES (?, ?, ?, ?)
                    """,
                    (
                        podcast_id, preview_timeline["sample_rate"],
                        preview_timeline["total_samples"],
                        json.dumps(preview_timeline),
                    ),
                )
                MediaStorageService.save_media(
                    connection=conn,
                    podcast_id=podcast_id,
                    media_type="audio",
                    file_path=audio,
                )

            result = AnimatedVideoService.generate(
                podcast_id,
                studio_mode="podcast",
            )
            with get_connection() as conn:
                video = conn.execute(
                    "SELECT media_data FROM podcast_media "
                    "WHERE podcast_id = ? AND media_type = 'video'",
                    (podcast_id,),
                ).fetchone()
                if video is None:
                    raise RuntimeError("Production renderer saved no preview")

            output_dir = ROOT / "outputs" / "video_quality_preview"
            output_dir.mkdir(parents=True, exist_ok=True)
            output_path = output_dir / (
                datetime.now().strftime("%Y%m%dT%H%M%S")
                + "_dual_host_musetalk.mp4"
            )
            output_path.write_bytes(bytes(video["media_data"]))
            print(json.dumps({
                "preview": str(output_path),
                "duration": result["duration"],
                "lip_sync": result["lip_sync"],
                "hosts": [speaker for speaker in ("Alex", "Sarah")],
                "resolution": result.get("resolution", "1280x720"),
            }, indent=2))
        finally:
            database.DB_PATH = original_db


if __name__ == "__main__":
    main()
