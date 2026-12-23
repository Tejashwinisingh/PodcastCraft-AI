from services.database import (
    get_connection,
    initialize_database
)


def main():

    initialize_database()

    connection = get_connection()

    try:

        tables = connection.execute("""
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
        """).fetchall()

        table_names = [
            row["name"]
            for row in tables
        ]

        print("\nAvailable tables:", table_names)

        assert "jobs" in table_names

        print("[PASS] Jobs table exists")

        assert "podcasts" in table_names

        print("[PASS] Podcasts table exists")

        podcast_columns = {
            row["name"]
            for row in connection.execute(
                "PRAGMA table_info(podcasts)"
            ).fetchall()
        }

        required_columns = {
            "job_id",
            "requested_duration",
            "actual_duration_seconds",
            "duration_report",
            "audio_duration_report",
            "duration_warning",
            "audio_duration_warning"
        }

        assert required_columns.issubset(
            podcast_columns
        )

        print("[PASS] Podcast schema migration")

        foreign_keys = connection.execute(
            "PRAGMA foreign_keys"
        ).fetchone()[0]

        assert foreign_keys == 1

        print("[PASS] Foreign keys enabled")

        journal_mode = connection.execute(
            "PRAGMA journal_mode"
        ).fetchone()[0]

        assert journal_mode.lower() == "wal"

        print("[PASS] WAL mode enabled")

        integrity = connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        assert integrity == "ok"

        print("[PASS] Database integrity")

        violations = connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        assert not violations

        print("[PASS] Foreign key integrity")

        print("\nAll database tests passed.")

    finally:

        connection.close()


if __name__ == "__main__":

    main()