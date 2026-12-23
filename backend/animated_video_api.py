import json
from uuid import UUID, uuid4
from contextlib import closing

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from services.database import ensure_video_job_columns, get_connection
from services.presentation_planner import MODES, normalize_grade, KIDS_GRADES, ACADEMIC_GRADES

router = APIRouter(tags=["Animated Video"])


@router.post(
    "/animated-video/{podcast_id}/generate",
    status_code=202
)
def generate_animated_video(
    podcast_id: UUID,
    studio_mode: str = "auto",
    grade: str | None = None,
):

    if studio_mode not in MODES:
        raise HTTPException(400, "Invalid studio mode")

    grade = (grade or "").strip() or None

    if studio_mode == "classroom" and normalize_grade(grade) not in (
        KIDS_GRADES | ACADEMIC_GRADES
    ):
        raise HTTPException(400, "Classroom video requires a supported grade")

    podcast_id = str(podcast_id)

    with closing(get_connection()) as conn:
        with conn:

            conn.execute("BEGIN IMMEDIATE")
            ensure_video_job_columns(conn)

            approved = conn.execute("""
                SELECT p.id
                FROM podcasts p
                JOIN podcast_timelines t
                    ON t.podcast_id = p.id
                JOIN podcast_media m
                    ON m.podcast_id = p.id
                WHERE p.id = ?
                AND p.status = 'COMPLETED'
                AND m.media_type = 'audio'
                AND NOT EXISTS (
                    SELECT 1 FROM privacy_quarantine q
                    WHERE q.audio_id = p.id
                    AND q.status = 'QUARANTINED'
                )
            """, (podcast_id,)).fetchone()

            if approved is None:
                raise HTTPException(
                    404,
                    "Approved audio or timeline unavailable"
                )

            existing = conn.execute("""
                SELECT id, status
                FROM video_jobs
                WHERE podcast_id = ?
                AND status IN ('QUEUED', 'PROCESSING')
            """, (podcast_id,)).fetchone()

            if existing:
                return {
                    "job_id": existing["id"],
                    "status": existing["status"]
                }

            job_id = str(uuid4())

            conn.execute("""
                INSERT INTO video_jobs (
                    id, podcast_id,
                    status, current_stage,
                    studio_mode, grade_level
                )
                VALUES (?, ?, 'QUEUED', 'Waiting for worker', ?, ?)
            """, (job_id, podcast_id, studio_mode, grade))

    return {
        "job_id": job_id,
        "status": "QUEUED"
    }


@router.get("/video-jobs/{job_id}")
def get_video_job(job_id: UUID):

    with closing(get_connection()) as conn:

        row = conn.execute("""
            SELECT j.*
            FROM video_jobs j
            JOIN podcasts p ON p.id = j.podcast_id
            WHERE j.id = ?
            AND p.status = 'COMPLETED'
            AND NOT EXISTS (
                SELECT 1 FROM privacy_quarantine q
                WHERE q.audio_id = p.id
                AND q.status = 'QUARANTINED'
            )
        """, (str(job_id),)).fetchone()

        if row is None:
            raise HTTPException(404, "Video job not found")

        result = dict(row)

        if result["result"]:
            result["result"] = json.loads(result["result"])

        return result


@router.get("/animated-video/{podcast_id}")
def get_animated_video(podcast_id: UUID):

    with closing(get_connection()) as conn:

        row = conn.execute("""
            SELECT a.rowid AS preview_id
            FROM animated_previews a
            JOIN podcasts p ON p.id = a.podcast_id
            WHERE p.id = ?
            AND p.status = 'COMPLETED'
            AND NOT EXISTS (
                SELECT 1 FROM privacy_quarantine q
                WHERE q.audio_id = p.id
                AND q.status = 'QUARANTINED'
            )
        """, (str(podcast_id),)).fetchone()

        if row is None:
            raise HTTPException(
                404,
                "Animated preview unavailable"
            )

        preview_id = row["preview_id"]

    def stream_preview():
        with closing(get_connection()) as conn:
            with conn.blobopen(
                "animated_previews", "media_data", preview_id, readonly=True
            ) as blob:
                while chunk := blob.read(1024 * 1024):
                    yield chunk

    return StreamingResponse(
            stream_preview(),
            media_type="video/mp4",
            headers={"Cache-Control": "no-store"}
        )
