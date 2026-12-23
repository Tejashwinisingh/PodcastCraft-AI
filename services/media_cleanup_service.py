import hashlib
from pathlib import Path
from contextlib import closing
from uuid import UUID
from services.database import get_connection


class MediaCleanupService:

    OUTPUT_DIR = Path(__file__).resolve().parents[1] / "outputs"

    @classmethod
    def cleanup_audio(cls, podcast_id):

        podcast_id = str(UUID(str(podcast_id)))
        root = cls.OUTPUT_DIR.resolve()
        folder = root / podcast_id

        if folder.resolve() != folder:
            raise ValueError("Unsafe directory")

        mp3 = folder / "podcast.mp3"

        if not mp3.is_file() or mp3.is_symlink():
            return False

        with closing(get_connection()) as conn:

            conn.execute("BEGIN IMMEDIATE")

            row = conn.execute("""
                SELECT m.id, m.file_size
                FROM podcast_media m
                JOIN podcasts p ON p.id = m.podcast_id
                WHERE m.podcast_id = ?
                AND m.media_type = 'audio'
                AND p.status = 'COMPLETED'
                AND NOT EXISTS (
                    SELECT 1 FROM privacy_quarantine q
                    WHERE q.audio_id = p.id
                    AND q.status = 'QUARANTINED'
                )
            """, (podcast_id,)).fetchone()

            if row is None:
                return False

            with mp3.open("rb") as source:
                disk_hash = hashlib.file_digest(
                    source, "sha256"
                ).hexdigest()

            db_hash = hashlib.sha256()

            with conn.blobopen(
                "podcast_media",
                "media_data",
                row["id"],
                readonly=True
            ) as blob:
                while chunk := blob.read(1048576):
                    db_hash.update(chunk)

            if disk_hash != db_hash.hexdigest():
                raise IOError("Media integrity mismatch")

            if mp3.stat().st_size != row["file_size"]:
                raise IOError("Media size mismatch")

            segments = folder / "segments"

            if segments.is_dir() and not segments.is_symlink():
                for path in segments.glob("*.wav"):
                    if path.is_file() and not path.is_symlink():
                        path.unlink()

                if not any(segments.iterdir()):
                    segments.rmdir()

            wav = folder / "podcast.wav"

            if wav.is_file() and not wav.is_symlink():
                wav.unlink()

            mp3.unlink()

            if not any(folder.iterdir()):
                folder.rmdir()

            conn.commit()

        print("Temporary audio files cleaned:", podcast_id)
        return True
