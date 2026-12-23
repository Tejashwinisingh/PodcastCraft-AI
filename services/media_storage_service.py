from pathlib import Path
from contextlib import closing
from services.database import get_connection


class MediaStorageService:

    TYPES = {
        "audio": (".mp3", "audio/mpeg"),
        "video": (".mp4", "video/mp4")
    }

    @classmethod
    def save_media(cls, connection, podcast_id,
                   media_type, file_path):

        if media_type not in cls.TYPES:
            raise ValueError("Unsupported media type.")

        extension, mime_type = cls.TYPES[media_type]
        path = Path(file_path)

        if not path.is_file():
            raise FileNotFoundError("Media file not found.")

        if path.suffix.lower() != extension:
            raise ValueError("Invalid media extension.")

        podcast = connection.execute(
            "SELECT status FROM podcasts WHERE id = ?",
            (podcast_id,)
        ).fetchone()

        if not podcast or podcast["status"] != "COMPLETED":
            raise ValueError("Podcast is not approved for storage.")

        blocked = connection.execute("""
            SELECT 1 FROM privacy_quarantine
            WHERE audio_id = ? AND status = 'QUARANTINED'
        """, (podcast_id,)).fetchone()

        if blocked:
            raise PermissionError("Media is quarantined.")

        size = path.stat().st_size

        if size <= 0:
            raise ValueError("Empty media file.")

        cursor = connection.execute("""
            INSERT INTO podcast_media (
                podcast_id, media_type, file_name,
                mime_type, file_size, media_data
            )
            VALUES (?, ?, ?, ?, ?, zeroblob(?))
            ON CONFLICT(podcast_id, media_type)
            DO UPDATE SET
                file_name = excluded.file_name,
                mime_type = excluded.mime_type,
                file_size = excluded.file_size,
                media_data = excluded.media_data
        """, (
            podcast_id, media_type,
            "podcast" + extension,
            mime_type, size, size
        ))

        row = connection.execute("""
            SELECT id FROM podcast_media
            WHERE podcast_id = ? AND media_type = ?
        """, (podcast_id, media_type)).fetchone()

        with path.open("rb") as source:
            with connection.blobopen(
                "podcast_media", "media_data",
                row["id"], readonly=False
            ) as blob:
                while chunk := source.read(1024 * 1024):
                    blob.write(chunk)

                if blob.tell() != size:
                    raise IOError("Media size mismatch.")

        return size

    @staticmethod
    def list_media():
        with closing(get_connection()) as connection:
            rows = connection.execute("""
                SELECT podcast_id, media_type,
                       file_name, mime_type,
                       file_size, created_at
                FROM podcast_media
            """).fetchall()

            return [dict(row) for row in rows]
