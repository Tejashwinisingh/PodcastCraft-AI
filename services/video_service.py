from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import closing
from uuid import UUID

from agents.video_agent import VideoAgent
from services.database import get_connection
from services.media_storage_service import MediaStorageService
from services.resource_scheduler import resource_slot_required


class VideoService:

    ROOT = Path(__file__).resolve().parents[1]

    @classmethod
    @resource_slot_required()
    def generate_video(cls, podcast_id):

        podcast_id = str(UUID(str(podcast_id)))

        image = cls.ROOT / "assets/studio/podcast_studio.webp"

        if not image.is_file():
            raise FileNotFoundError("Studio image missing")

        with TemporaryDirectory(prefix="podcast_video_") as directory:

            temp = Path(directory)
            audio = temp / "podcast.mp3"

            with closing(get_connection()) as conn:

                conn.execute("BEGIN")

                row = conn.execute("""
                    SELECT m.id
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
                    raise ValueError("Approved audio unavailable")

                with conn.blobopen(
                    "podcast_media", "media_data",
                    row["id"], readonly=True
                ) as blob:
                    with audio.open("wb") as target:
                        while chunk := blob.read(1048576):
                            target.write(chunk)

            agent = VideoAgent()
            agent.output_dir = temp / "videos"

            result = agent.run(
                audio_path=str(audio),
                image_path=str(image),
                video_id=podcast_id
            )

            if result.get("status") != "COMPLETED":
                raise RuntimeError("Video generation failed")

            video = Path(result["video_path"]).resolve()

            if not video.is_relative_to(temp.resolve()):
                raise RuntimeError("Unsafe video output path")

            with closing(get_connection()) as conn:
                with conn:
                    conn.execute("BEGIN IMMEDIATE")

                    size = MediaStorageService.save_media(
                        connection=conn,
                        podcast_id=podcast_id,
                        media_type="video",
                        file_path=video
                    )

            return {
                "podcast_id": podcast_id,
                "status": "COMPLETED",
                "video_url": f"/video/{podcast_id}",
                "file_size": size
            }


