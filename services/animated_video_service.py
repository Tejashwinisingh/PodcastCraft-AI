import json
from pathlib import Path
from uuid import UUID
from tempfile import TemporaryDirectory
from contextlib import closing

from services.database import get_connection
from services.environment_service import EnvironmentService
from services.intelligent_video_renderer import IntelligentVideoRenderer
from services.studio_face_animation_service import StudioFaceAnimationService
from services.wav2lip_studio_service import Wav2LipStudioService
from services.media_storage_service import MediaStorageService
from services.presentation_planner import analyze, hints_from_prompt, plan
from agents.host_director_agent import HostDirectorAgent
from backend import config


class AnimatedVideoService:

    ROOT = Path(__file__).resolve().parents[1]

    @staticmethod
    def _save_preview(connection, podcast_id, video, duration):
        size = video.stat().st_size
        connection.execute(
            """INSERT INTO animated_previews
               (podcast_id, duration, preview_start, media_data)
               VALUES (?, ?, ?, zeroblob(?))
               ON CONFLICT(podcast_id) DO UPDATE SET
                   duration = excluded.duration,
                   preview_start = excluded.preview_start,
                   media_data = excluded.media_data""",
            (podcast_id, duration, 0, size),
        )
        row = connection.execute(
            "SELECT rowid FROM animated_previews WHERE podcast_id = ?",
            (podcast_id,),
        ).fetchone()
        with video.open("rb") as source:
            with connection.blobopen(
                "animated_previews", "media_data", row["rowid"], readonly=False
            ) as blob:
                while chunk := source.read(1024 * 1024):
                    blob.write(chunk)

    @staticmethod
    def _load_script(raw):

        script = json.loads(raw)

        if not isinstance(script, dict) or not script.get("dialogue"):
            raise ValueError("Approved script is unavailable")

        return script

    @classmethod
    def generate(
        cls,
        podcast_id,
        studio_mode="auto",
        grade=None,
        progress_callback=None,
    ):

        podcast_id = str(UUID(str(podcast_id)))

        with TemporaryDirectory(prefix="studio_video_") as directory:

            temp = Path(directory)
            audio = temp / "podcast.mp3"

            with closing(get_connection()) as conn:

                conn.execute("BEGIN")

                row = conn.execute("""
                    SELECT
                        m.id,
                        t.timeline_json,
                        p.script,
                        j.user_prompt
                    FROM podcast_media m
                    JOIN podcasts p
                        ON p.id = m.podcast_id
                    JOIN podcast_timelines t
                        ON t.podcast_id = p.id
                    LEFT JOIN jobs j
                        ON j.id = p.job_id
                    WHERE p.id = ?
                    AND m.media_type = 'audio'
                    AND p.status = 'COMPLETED'
                    AND NOT EXISTS (
                        SELECT 1
                        FROM privacy_quarantine q
                        WHERE q.audio_id = p.id
                        AND q.status = 'QUARANTINED'
                    )
                """, (podcast_id,)).fetchone()

                if row is None:
                    raise ValueError(
                        "Approved audio or timeline unavailable"
                    )

                timeline = json.loads(row["timeline_json"])
                script = cls._load_script(row["script"])
                prompt = row["user_prompt"] or ""

                with conn.blobopen(
                    "podcast_media",
                    "media_data",
                    row["id"],
                    readonly=True,
                ) as blob:

                    with audio.open("wb") as target:
                        while chunk := blob.read(1048576):
                            target.write(chunk)

            mode = studio_mode or "auto"
            resolved_grade = (grade or "").strip() or None

            if mode == "auto":
                hinted_mode, hinted_grade = hints_from_prompt(prompt)
                if hinted_mode != "auto":
                    mode = hinted_mode
                if resolved_grade is None:
                    resolved_grade = hinted_grade

            analysis = analyze(script, mode, resolved_grade)
            environment = EnvironmentService.configure(analysis)
            hosts = HostDirectorAgent().run(script, environment)
            visual_plan = plan(script, analysis)
            segments = timeline.get("segments") or []
            scenes = visual_plan["scenes"]

            if len(scenes) != len(segments):
                raise ValueError("Script and timeline length mismatch")

            for index, segment in enumerate(segments):
                if scenes[index]["speaker"] != segment["speaker"]:
                    raise ValueError("Script and timeline speaker mismatch")
                scenes[index]["segment_id"] = index

            studio_animation = None
            use_integrated_studio = (
                hosts["voice_mode"] == "dual"
                and analysis["environment"] in {
                    "professional_studio",
                    "technology_studio",
                    "research_studio",
                }
            )
            if use_integrated_studio and config.ENABLE_MUSETALK:
                studio_animation = StudioFaceAnimationService.generate(
                    audio,
                    timeline,
                    hosts["hosts"],
                    temp / "studio_animation",
                )
            elif use_integrated_studio and config.ENABLE_WAV2LIP:
                studio_animation = Wav2LipStudioService.generate(
                    audio,
                    timeline,
                    hosts["hosts"],
                    temp / "studio_animation",
                )

            output = temp / "lesson.mp4"

            rendered = IntelligentVideoRenderer().run(
                plan={
                    "scenes": scenes,
                    "studio_animation": studio_animation,
                    "studio_image": (
                        str(StudioFaceAnimationService.STUDIO_IMAGE)
                        if use_integrated_studio else None
                    ),
                },
                environment=environment,
                hosts=hosts,
                timeline=timeline,
                audio_path=audio,
                output_path=output,
                progress_callback=progress_callback,
            )

            video = Path(rendered["video_path"]).resolve()

            if not video.is_relative_to(temp.resolve()):
                raise RuntimeError("Unsafe output path")

            if not video.is_file():
                raise RuntimeError("Video output missing")

            with closing(get_connection()) as conn:

                with conn:

                    conn.execute("BEGIN IMMEDIATE")

                    approved = conn.execute("""
                        SELECT id FROM podcasts p
                        WHERE id = ?
                        AND status = 'COMPLETED'
                        AND NOT EXISTS (
                            SELECT 1
                            FROM privacy_quarantine q
                            WHERE q.audio_id = p.id
                            AND q.status = 'QUARANTINED'
                        )
                    """, (podcast_id,)).fetchone()

                    if approved is None:
                        raise ValueError("Podcast no longer approved")

                    cls._save_preview(
                        conn, podcast_id, video, rendered["duration"]
                    )

                    MediaStorageService.save_media(
                        connection=conn,
                        podcast_id=podcast_id,
                        media_type="video",
                        file_path=video,
                    )

            if studio_animation is not None:
                lip_sync = (
                    "wav2lip"
                    if studio_animation.get("animation_model") == "Wav2Lip-SD-GAN"
                    else "musetalk"
                )
            elif use_integrated_studio:
                lip_sync = "disabled_by_default_for_resource_safety"
            else:
                lip_sync = "not_available_for_this_studio_mode"

            return {
                "podcast_id": podcast_id,
                "status": "COMPLETED",
                "generation_mode": "intelligent_studio",
                "environment": analysis["environment"],
                "visual_style": analysis["visual_style"],
                "voice_mode": hosts["voice_mode"],
                "host_count": hosts["host_count"],
                "lip_sync": lip_sync,
                "duration": rendered["duration"],
                "preview_start": 0,
                "video_url": f"/animated-video/{podcast_id}",
                "download_url": f"/video/{podcast_id}",
            }
