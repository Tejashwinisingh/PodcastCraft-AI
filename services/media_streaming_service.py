import re
from contextlib import closing

from fastapi import HTTPException
from fastapi.responses import StreamingResponse
from services.database import get_connection


def stream_media(podcast_id, media_type, request):

    podcast_id = str(podcast_id)

    with closing(get_connection()) as conn:

        blocked = conn.execute("""
            SELECT 1 FROM privacy_quarantine
            WHERE audio_id = ?
            AND status = 'QUARANTINED'
        """, (podcast_id,)).fetchone()

        if blocked:
            raise HTTPException(403, "Media restricted.")

        row = conn.execute("""
            SELECT m.id, m.file_size, m.mime_type
            FROM podcast_media m
            JOIN podcasts p ON p.id = m.podcast_id
            WHERE m.podcast_id = ?
            AND m.media_type = ?
            AND p.status = 'COMPLETED'
        """, (podcast_id, media_type)).fetchone()

    if row is None:
        raise HTTPException(404, "Media not found.")

    size = row["file_size"]
    start, end = 0, size - 1
    status = 200

    headers = {
        "Accept-Ranges": "bytes",
        "Cache-Control": "no-store"
    }

    range_header = request.headers.get("range")

    if range_header:

        match = re.fullmatch(
            r"bytes=(\d*)-(\d*)", range_header
        )

        def invalid_range():
            raise HTTPException(
                416,
                "Invalid byte range.",
                headers={
                    "Content-Range": f"bytes */{size}"
                }
            )

        if not match:
            invalid_range()

        first, last = match.groups()

        if not first:
            if not last or int(last) <= 0:
                invalid_range()
            start = max(0, size - int(last))
        else:
            start = int(first)
            if last:
                end = min(int(last), size - 1)

        if start >= size or start > end:
            invalid_range()

        status = 206
        headers["Content-Range"] = (
            f"bytes {start}-{end}/{size}"
        )

    length = end - start + 1
    headers["Content-Length"] = str(length)

    def generate():
        with closing(get_connection()) as conn:
            with conn.blobopen(
                "podcast_media",
                "media_data",
                row["id"],
                readonly=True
            ) as blob:

                blob.seek(start)
                remaining = length

                while remaining > 0:
                    chunk = blob.read(
                        min(65536, remaining)
                    )
                    if not chunk:
                        break
                    remaining -= len(chunk)
                    yield chunk

    return StreamingResponse(
        generate(),
        status_code=status,
        media_type=row["mime_type"],
        headers=headers
    )
