from uuid import UUID
from datetime import datetime, timezone
from contextlib import closing

from services.database import get_connection


class PrivacyQuarantineService:

    @staticmethod
    def timestamp():

        return datetime.now(timezone.utc).isoformat()

    def is_quarantined(self, audio_id):

        audio_id = str(UUID(str(audio_id)))

        with closing(get_connection()) as connection:

            row = connection.execute("""
                SELECT status
                FROM privacy_quarantine
                WHERE audio_id = ?
            """, (audio_id,)).fetchone()

            return (
                row is not None
                and row["status"] == "QUARANTINED"
            )

    def quarantine(self, audio_id):

        audio_id = str(UUID(str(audio_id)))

        reason = "Historical sensitive information detected"

        with closing(get_connection()) as connection:

            with connection:

                connection.execute("""
                    INSERT INTO privacy_quarantine (
                        audio_id,
                        reason,
                        status,
                        created_at,
                        released_at
                    )
                    VALUES (?, ?, 'QUARANTINED', ?, NULL)

                    ON CONFLICT(audio_id) DO UPDATE SET
                        reason = excluded.reason,
                        status = 'QUARANTINED',
                        released_at = NULL
                """, (
                    audio_id,
                    reason,
                    self.timestamp()
                ))

        return {
            "audio_id": audio_id,
            "status": "QUARANTINED"
        }
