import json
import sqlite3
import argparse

from contextlib import closing

from services.database import DB_PATH
from services.privacy_service import PrivacyService
from services.privacy_audit_service import PrivacyAuditService
from services.privacy_metadata_service import PrivacyMetadataService


class SQLitePrivacyRemediation:

    JSON_FIELDS = {"result", "script"}

    def __init__(self):

        self.privacy = PrivacyService()
        self.audit = PrivacyAuditService()
        self.metadata = PrivacyMetadataService()

    PROTECTED_FIELDS = {
        "id",
        "job_id",
        "document_id",
        "podcast_id",
        "file_path",
        "audio_path",
        "wav_path",
        "mp3_path",
        "download_url",
        "audio_url",
        "speaker",
        "status",
        "method"
    }

    def sanitize_value(self, value, field=None):

        if field in self.PROTECTED_FIELDS:

            if self.audit.count_sensitive_values(value):
                raise RuntimeError(
                    "Sensitive pattern in protected operational field"
                )

            return value

        if isinstance(value, str):

            return self.privacy.sanitize_text(
                value
            )["text"]

        if isinstance(value, dict):

            return {
                key: self.sanitize_value(item, field=key)
                for key, item in value.items()
            }

        if isinstance(value, list):

            return [
                self.sanitize_value(item)
                for item in value
            ]

        return value

    def run(self, apply=False):

        report = {
            "mode": "APPLY" if apply else "DRY_RUN",
            "records_scanned": 0,
            "affected_records": 0,
            "sensitive_matches": 0,
            "updated_records": 0,
            "tables": {}
        }

        mode = "rw" if apply else "ro"

        with closing(sqlite3.connect(
            DB_PATH.resolve().as_uri() + "?mode=" + mode,
            uri=True,
            timeout=30
        )) as connection:

            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")

            try:

                connection.execute(
                    "BEGIN IMMEDIATE" if apply else "BEGIN"
                )

                if apply:

                    active = connection.execute("""
                        SELECT COUNT(*) FROM jobs
                        WHERE status IN ('QUEUED', 'PROCESSING')
                    """).fetchone()[0]

                    if active:
                        raise RuntimeError(
                            "Active jobs must be resolved first"
                        )

                for table, fields in self.audit.AUDIT_FIELDS.items():

                    stats = {
                        "records_scanned": 0,
                        "affected_records": 0,
                        "sensitive_matches": 0,
                        "updated_records": 0
                    }

                    rows = connection.execute(
                        f"SELECT id, {', '.join(fields)} "
                        f"FROM {table}"
                    ).fetchall()

                    for row in rows:

                        stats["records_scanned"] += 1

                        changes = {}

                        for field in fields:

                            value = row[field]

                            if value is None:
                                continue

                            if field in self.JSON_FIELDS:
                                value = json.loads(value)

                            count = self.audit.count_sensitive_values(
                                value
                            )

                            if not count:
                                continue

                            sanitized = self.sanitize_value(value)

                            if self.audit.count_sensitive_values(
                                sanitized
                            ):
                                raise RuntimeError(
                                    "Sanitization verification failed"
                                )

                            if field in self.JSON_FIELDS:

                                sanitized = json.dumps(
                                    sanitized,
                                    ensure_ascii=False
                                )

                            changes[field] = sanitized

                            stats["sensitive_matches"] += count

                        if changes:

                            if table == "jobs":

                                changes = self.metadata.prepare_job_changes(
                                    row, changes
                                )

                            elif table == "podcasts":

                                changes = self.metadata.prepare_podcast_changes(
                                    changes
                                )

                            stats["affected_records"] += 1

                            if apply:

                                assignments = ", ".join(
                                    f"{field} = ?"
                                    for field in changes
                                )

                                connection.execute(
                                    f"UPDATE {table} "
                                    f"SET {assignments} "
                                    "WHERE id = ?",
                                    (
                                        *changes.values(),
                                        row["id"]
                                    )
                                )

                                stats["updated_records"] += 1

                    report["tables"][table] = stats

                    for key, value in stats.items():
                        report[key] += value

                if apply:

                    violations = connection.execute(
                        "PRAGMA foreign_key_check"
                    ).fetchall()

                    if violations:
                        raise RuntimeError(
                            "Foreign key validation failed"
                        )

                    connection.commit()

                else:

                    connection.rollback()

            except Exception:

                connection.rollback()
                raise

        report["status"] = "COMPLETED"

        return report


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--apply",
        action="store_true"
    )

    args = parser.parse_args()

    report = SQLitePrivacyRemediation().run(
        apply=args.apply
    )

    print(json.dumps(report, indent=4))

    print("\nSQLITE REMEDIATION CHECK COMPLETED")
