import json
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from services.database import get_connection
from services.media_storage_service import MediaStorageService
from services.script_approval_service import ScriptApprovalService


class PodcastPersistenceService:

    @classmethod
    def save(cls, document_id, script, audio,
             duration, report=None, warning=None,
             approval_method="FACT_CHECK"):

        if approval_method not in ("FACT_CHECK", "HUMAN_REVIEW"):
            raise ValueError("Invalid approval method.")

        document_id = str(document_id)
        podcast_id = str(audio["job_id"])
        audio_path = Path(audio["mp3_path"])
        timeline = audio["timeline"]

        if podcast_id != document_id:
            raise ValueError("Podcast identity mismatch.")

        if not audio_path.is_file():
            raise FileNotFoundError("Audio file missing.")

        if audio["status"] != "COMPLETED":
            raise ValueError("Audio generation incomplete.")

        if not timeline.get("segments"):
            raise ValueError("Speaker timeline missing.")

        script_hash = ScriptApprovalService.hash_script(script)

        timestamp = datetime.now(timezone.utc).isoformat()

        with closing(get_connection()) as conn:
            with conn:

                conn.execute("BEGIN IMMEDIATE")

                approval = conn.execute("""
                    SELECT 1 FROM script_approvals
                    WHERE document_id = ?
                    AND script_hash = ?
                    AND decision = 'APPROVED'
                    AND approval_method = ?
                """, (
                    document_id,
                    script_hash,
                    approval_method
                )).fetchone()

                if not approval:
                    raise PermissionError(
                        "Verified script approval required."
                    )

                document = conn.execute("""
                    SELECT document_name FROM documents
                    WHERE id = ?
                """, (document_id,)).fetchone()

                if not document:
                    raise ValueError("Document not found.")

                conn.execute("""
                    INSERT INTO podcasts (
                        id,
                        document_id,
                        title,
                        document_name,
                        script,
                        audio_path,
                        total_segments,
                        status,
                        created_at,
                        requested_duration,
                        actual_duration_seconds,
                        audio_duration_report,
                        audio_duration_warning
                    )
                    VALUES (
                        ?, ?, ?, ?, ?, ?, ?,
                        ?, ?, ?, ?, ?, ?
                    )
                """, (
                    podcast_id,
                    document_id,
                    script["title"],
                    document["document_name"],
                    json.dumps(script, ensure_ascii=False),
                    str(audio_path),
                    audio["total_segments"],
                    "COMPLETED",
                    timestamp,
                    duration,
                    (report or {}).get("actual_seconds"),
                    json.dumps(report),
                    warning
                ))

                conn.execute("""
                    INSERT INTO podcast_timelines (
                        podcast_id,
                        sample_rate,
                        total_samples,
                        timeline_json
                    )
                    VALUES (?, ?, ?, ?)
                """, (
                    podcast_id,
                    timeline["sample_rate"],
                    timeline["total_samples"],
                    json.dumps(timeline)
                ))

                size = MediaStorageService.save_media(
                    connection=conn,
                    podcast_id=podcast_id,
                    media_type="audio",
                    file_path=audio_path
                )

        return {
            "podcast_id": podcast_id,
            "persisted": True,
            "file_size": size,
            "download_url": f"/audio/{podcast_id}"
        }
