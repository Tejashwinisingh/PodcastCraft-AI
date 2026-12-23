import json
import sqlite3

from pathlib import Path
from contextlib import closing

from services.privacy_service import PrivacyService
from services.database import DB_PATH


class PrivacyAuditService:

    AUDIT_FIELDS = {
        "jobs": [
            "document_name",
            "user_prompt",
            "result",
            "error"
        ],
        "podcasts": [
            "title",
            "document_name",
            "script",
            "research_notes"
        ]
    }

    def __init__(self):

        self.privacy = PrivacyService()

    def count_sensitive_values(self, value):

        if isinstance(value, str):

            return self.privacy.sanitize_text(
                value
            )["total_redactions"]

        if isinstance(value, dict):

            return sum(
                self.count_sensitive_values(item)
                for item in value.values()
            )

        if isinstance(value, list):

            return sum(
                self.count_sensitive_values(item)
                for item in value
            )

        return 0

    def audit_database(self, database_path=DB_PATH):

        path = Path(database_path).resolve()

        if not path.is_file():
            raise FileNotFoundError("Database not found")

        report = {}

        with closing(
            sqlite3.connect(
                path.as_uri() + "?mode=ro",
                uri=True,
                timeout=30
            )
        ) as connection:

            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN")

            for table, fields in self.AUDIT_FIELDS.items():

                columns = {
                    row["name"]
                    for row in connection.execute(
                        f"PRAGMA table_info({table})"
                    )
                }

                available = [
                    field for field in fields
                    if field in columns
                ]

                if not available or "id" not in columns:

                    report[table] = {
                        "status": "SKIPPED"
                    }

                    continue

                rows = connection.execute(
                    f"SELECT id, {', '.join(available)} "
                    f"FROM {table}"
                )

                scanned = 0
                affected = 0
                total = 0
                field_counts = {
                    field: 0 for field in available
                }

                for row in rows:

                    scanned += 1
                    row_count = 0

                    for field in available:

                        value = row[field]

                        if field in ("result", "script"):

                            try:
                                value = json.loads(value)
                            except (ValueError, TypeError):
                                pass

                        count = self.count_sensitive_values(
                            value
                        )

                        field_counts[field] += count
                        row_count += count

                    if row_count:
                        affected += 1

                    total += row_count

                report[table] = {
                    "records_scanned": scanned,
                    "affected_records": affected,
                    "sensitive_matches": total,
                    "field_counts": field_counts
                }

        return report


if __name__ == "__main__":

    service = PrivacyAuditService()

    databases = [
        DB_PATH,
        DB_PATH.parent / "podcastcraft_backup.db"
    ]

    for database in databases:

        if database.is_file():

            print(f"\nDatabase: {database.name}")

            report = service.audit_database(database)

            print(json.dumps(report, indent=4))

    print("\nPRIVACY AUDIT COMPLETED")
