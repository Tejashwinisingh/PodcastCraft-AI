import sqlite3

from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent

DB_PATH = BASE_DIR / "data" / "podcastcraft.db"


def get_connection():

    DB_PATH.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    connection = sqlite3.connect(
        DB_PATH,
        timeout=30
    )

    connection.row_factory = sqlite3.Row

    connection.execute(
        "PRAGMA foreign_keys = ON"
    )

    connection.execute(
        "PRAGMA busy_timeout = 30000"
    )

    return connection


def migrate_podcasts_table(connection):

    existing_columns = {
        row["name"]
        for row in connection.execute(
            "PRAGMA table_info(podcasts)"
        ).fetchall()
    }

    new_columns = {
        "job_id": "TEXT REFERENCES jobs(id)",
        "requested_duration": "INTEGER",
        "actual_duration_seconds": "REAL",
        "duration_report": "TEXT",
        "audio_duration_report": "TEXT",
        "duration_warning": "TEXT",
        "audio_duration_warning": "TEXT"
    }

    for column_name, column_type in new_columns.items():

        if column_name not in existing_columns:

            connection.execute(
                f"ALTER TABLE podcasts "
                f"ADD COLUMN {column_name} {column_type}"
            )

            print(
                f"Migration: Added {column_name}"
            )


def ensure_video_job_columns(connection):

    columns = {
        row["name"]
        for row in connection.execute(
            "PRAGMA table_info(video_jobs)"
        )
    }

    if not columns:
        return

    if "studio_mode" not in columns:
        connection.execute(
            "ALTER TABLE video_jobs "
            "ADD COLUMN studio_mode TEXT DEFAULT 'auto'"
        )

    if "grade_level" not in columns:
        connection.execute(
            "ALTER TABLE video_jobs "
            "ADD COLUMN grade_level TEXT"
        )


def migrate_jobs_voice_mode(connection):

    columns = {
        row["name"]
        for row in connection.execute(
            "PRAGMA table_info(jobs)"
        ).fetchall()
    }

    if "voice_mode" not in columns:

        connection.execute("""
            ALTER TABLE jobs
            ADD COLUMN voice_mode TEXT
            NOT NULL DEFAULT 'dual'
            CHECK(voice_mode IN ('male', 'female', 'dual'))
        """)

        print("Migration: Added jobs.voice_mode")


def initialize_database():

    connection = get_connection()

    try:

        connection.execute(
            "PRAGMA journal_mode = WAL"
        )

        connection.execute("BEGIN IMMEDIATE")

        # 1. Background jobs table

        connection.execute("""
            CREATE TABLE IF NOT EXISTS jobs (

                id TEXT PRIMARY KEY,

                document_name TEXT NOT NULL,

                file_path TEXT NOT NULL,

                user_prompt TEXT NOT NULL,

                requested_duration INTEGER NOT NULL
                    CHECK(requested_duration > 0),

                status TEXT NOT NULL DEFAULT 'QUEUED'
                    CHECK(status IN (
                        'QUEUED',
                        'PROCESSING',
                        'COMPLETED',
                        'REVIEW_REQUIRED',
                        'FAILED'
                    )),

                current_stage TEXT DEFAULT 'QUEUED',

                result TEXT,

                error TEXT,

                created_at TEXT NOT NULL,

                started_at TEXT,

                completed_at TEXT

            )
        """)

        # 2. Podcasts table

        connection.execute("""
            CREATE TABLE IF NOT EXISTS podcasts (

                id TEXT PRIMARY KEY,

                document_id TEXT,

                title TEXT NOT NULL,

                document_name TEXT,

                script TEXT NOT NULL,

                research_notes TEXT,

                audio_path TEXT NOT NULL,

                total_pages INTEGER DEFAULT 0,

                total_chunks INTEGER DEFAULT 0,

                total_segments INTEGER DEFAULT 0,

                execution_time REAL DEFAULT 0,

                status TEXT NOT NULL,

                created_at TEXT NOT NULL

            )
        """)

        # 3. Safe schema migration

        migrate_podcasts_table(connection)
        migrate_jobs_voice_mode(connection)


        # Privacy quarantine registry

        connection.execute("""
            CREATE TABLE IF NOT EXISTS privacy_quarantine (

                audio_id TEXT PRIMARY KEY,

                reason TEXT NOT NULL,

                status TEXT NOT NULL DEFAULT 'QUARANTINED'
                    CHECK(status IN (
                        'QUARANTINED',
                        'RELEASED'
                    )),

                created_at TEXT NOT NULL,

                released_at TEXT

            )
        """)

        # 4. Database indexes

        connection.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_jobs_status
            ON jobs(status)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_jobs_created_at
            ON jobs(created_at)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_jobs_queue
            ON jobs(status, created_at)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_podcasts_created_at
            ON podcasts(created_at)
        """)

        connection.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS
            idx_podcasts_job_id
            ON podcasts(job_id)
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS documents (
                id TEXT PRIMARY KEY,
                document_name TEXT NOT NULL,
                file_path TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS script_approvals (
                document_id TEXT NOT NULL,
                script_hash TEXT NOT NULL,
                decision TEXT NOT NULL CHECK (
                    decision IN (
                        'APPROVED',
                        'REVISE',
                        'HUMAN_REVIEW'
                    )
                ),
                attempt INTEGER NOT NULL CHECK (attempt > 0),
                approval_method TEXT CHECK (
                    approval_method IN (
                        'FACT_CHECK',
                        'HUMAN_REVIEW'
                    )
                ),
                created_at TEXT NOT NULL
                    DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (document_id, script_hash),
                FOREIGN KEY (document_id)
                    REFERENCES documents(id)
                    ON DELETE CASCADE
            )
        """)

        # Media storage and video processing
        connection.execute("CREATE TABLE IF NOT EXISTS podcast_media (\n    id INTEGER PRIMARY KEY AUTOINCREMENT,\n    podcast_id TEXT NOT NULL,\n    media_type TEXT NOT NULL CHECK (media_type IN ('audio', 'video')),\n    file_name TEXT NOT NULL,\n    mime_type TEXT NOT NULL,\n    file_size INTEGER NOT NULL CHECK (file_size > 0),\n    media_data BLOB NOT NULL,\n    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,\n    UNIQUE (podcast_id, media_type),\n    FOREIGN KEY (podcast_id) REFERENCES podcasts(id) ON DELETE CASCADE\n)")

        connection.execute('CREATE TABLE IF NOT EXISTS podcast_timelines (\n                podcast_id TEXT PRIMARY KEY,\n                sample_rate INTEGER NOT NULL,\n                total_samples INTEGER NOT NULL,\n                timeline_json TEXT NOT NULL,\n                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,\n                FOREIGN KEY (podcast_id)\n                    REFERENCES podcasts(id)\n                    ON DELETE CASCADE\n            )')

        connection.execute("CREATE TABLE IF NOT EXISTS video_jobs (\n    id TEXT PRIMARY KEY,\n    podcast_id TEXT NOT NULL,\n    status TEXT NOT NULL CHECK (\n        status IN (\n            'QUEUED',\n            'PROCESSING',\n            'COMPLETED',\n            'FAILED'\n        )\n    ),\n    current_stage TEXT,\n    result TEXT,\n    error TEXT,\n    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,\n    started_at DATETIME,\n    completed_at DATETIME,\n    FOREIGN KEY (podcast_id)\n        REFERENCES podcasts(id)\n        ON DELETE CASCADE\n)")

        connection.execute('CREATE TABLE IF NOT EXISTS animated_previews (\n    podcast_id TEXT PRIMARY KEY,\n    duration REAL NOT NULL,\n    preview_start REAL NOT NULL,\n    media_data BLOB NOT NULL,\n    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,\n    FOREIGN KEY (podcast_id)\n        REFERENCES podcasts(id)\n        ON DELETE CASCADE\n)')

        connection.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_active_video_job\nON video_jobs(podcast_id)\nWHERE status IN ('QUEUED', 'PROCESSING')\n")

        ensure_video_job_columns(connection)

        connection.commit()

        print(
            "SQLite database initialized successfully."
        )

        print(
            f"Database location: {DB_PATH}"
        )

    except Exception:

        connection.rollback()

        raise

    finally:

        connection.close()


if __name__ == "__main__":

    initialize_database()