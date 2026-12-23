import json
import sqlite3

from contextlib import closing
from pathlib import Path

from services.database import DB_PATH
from services.privacy_audit_service import PrivacyAuditService


def run():

    audit = PrivacyAuditService()

    report = {
        "affected_jobs": [],
        "affected_podcasts": []
    }

    with closing(
        sqlite3.connect(
            DB_PATH.resolve().as_uri() + "?mode=ro",
            uri=True
        )
    ) as connection:

        connection.row_factory = sqlite3.Row
        connection.execute("BEGIN")

        jobs = connection.execute("""
            SELECT id, status, result
            FROM jobs
        """)

        for job in jobs:

            if not job["result"]:
                continue

            result = json.loads(job["result"])

            count = audit.count_sensitive_values(result)

            if count:

                report["affected_jobs"].append({
                    "job_id": job["id"],
                    "status": job["status"],
                    "sensitive_matches": count
                })

        podcasts = connection.execute("""
            SELECT id, job_id, script,
                   research_notes, audio_path
            FROM podcasts
        """)

        for podcast in podcasts:

            script = json.loads(podcast["script"])

            script_count = audit.count_sensitive_values(
                script
            )

            notes_count = audit.count_sensitive_values(
                podcast["research_notes"]
            )

            if script_count or notes_count:

                audio_path = Path(podcast["audio_path"])

                if not audio_path.is_absolute():
                    audio_path = DB_PATH.parent.parent / audio_path

                report["affected_podcasts"].append({
                    "podcast_id": podcast["id"],
                    "job_id": podcast["job_id"],
                    "script_matches": script_count,
                    "research_matches": notes_count,
                    "audio_exists": audio_path.is_file(),
                    "audio_review_required": script_count > 0
                })

    return report


if __name__ == "__main__":

    print(json.dumps(run(), indent=4))

    print("\nSQLITE REMEDIATION INSPECTION COMPLETED")
