import sqlite3
import tempfile
import unittest

from pathlib import Path
from uuid import uuid4
from contextlib import closing
from unittest.mock import patch

from services.podcast_persistence_service import (
    PodcastPersistenceService
)
from services.script_approval_service import (
    ScriptApprovalService
)
from services.media_storage_service import (
    MediaStorageService
)


class PersistenceTests(unittest.TestCase):

    def setUp(self):

        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        self.root = Path(self.temp.name)
        self.db = self.root / "test.db"

        with closing(sqlite3.connect(
            "data/podcastcraft.db"
        )) as source:
            with closing(sqlite3.connect(self.db)) as target:
                source.backup(target)

        self.document_id = str(uuid4())

        self.script = {
            "title": "Persistence Test",
            "dialogue": [
                {
                    "speaker": "Alex",
                    "text": "Java supports object-oriented programming."
                },
                {
                    "speaker": "Sarah",
                    "text": "Java supports encapsulation."
                }
            ]
        }

        self.mp3 = self.root / "podcast.mp3"

        # Synthetic bytes for storage testing only.
        self.mp3.write_bytes(b"test-audio-data" * 100)

        self.audio = {
            "job_id": self.document_id,
            "status": "COMPLETED",
            "mp3_path": str(self.mp3),
            "total_segments": 2,
            "timeline": {
                "sample_rate": 24000,
                "total_samples": 48000,
                "duration": 2,
                "segments": [
                    {
                        "speaker": "Alex",
                        "start_sample": 0,
                        "end_sample": 24000
                    },
                    {
                        "speaker": "Sarah",
                        "start_sample": 24000,
                        "end_sample": 48000
                    }
                ]
            }
        }

        for module in [
            "services.podcast_persistence_service",
            "services.script_approval_service"
        ]:
            mock = patch(
                module + ".get_connection",
                side_effect=self.connection
            )
            mock.start()
            self.addCleanup(mock.stop)

        with closing(self.connection()) as conn:
            with conn:
                conn.execute("""
                    INSERT INTO documents (
                        id, document_name, file_path
                    )
                    VALUES (?, ?, ?)
                """, (
                    self.document_id,
                    "test.txt",
                    str(self.root / "test.txt")
                ))

    def connection(self):
        conn = sqlite3.connect(self.db)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def approve(self):
        ScriptApprovalService.record_decision(
            self.document_id,
            self.script,
            "APPROVED",
            1
        )

    def save(self):
        return PodcastPersistenceService.save(
            document_id=self.document_id,
            script=self.script,
            audio=self.audio,
            duration=1
        )

    def counts(self):

        with closing(self.connection()) as conn:

            return [
                conn.execute(
                    f"SELECT COUNT(*) FROM {table} "
                    f"WHERE {column} = ?",
                    (self.document_id,)
                ).fetchone()[0]

                for table, column in [
                    ("podcasts", "id"),
                    ("podcast_media", "podcast_id"),
                    ("podcast_timelines", "podcast_id")
                ]
            ]

    def test_01_unapproved_blocked(self):

        with self.assertRaises(PermissionError):
            self.save()

        self.assertEqual(self.counts(), [0, 0, 0])

    def test_02_approved_persistence(self):

        self.approve()

        result = self.save()

        self.assertTrue(result["persisted"])
        self.assertEqual(self.counts(), [1, 1, 1])

    def test_03_blob_integrity(self):

        self.approve()
        self.save()

        with closing(self.connection()) as conn:

            row = conn.execute("""
                SELECT media_data, file_size
                FROM podcast_media
                WHERE podcast_id = ?
                AND media_type = 'audio'
            """, (self.document_id,)).fetchone()

        self.assertEqual(
            row["media_data"],
            self.mp3.read_bytes()
        )

        self.assertEqual(
            row["file_size"],
            self.mp3.stat().st_size
        )

    def test_04_transaction_rollback(self):

        self.approve()

        original = MediaStorageService.save_media

        def fail_after_storage(*args, **kwargs):
            original(*args, **kwargs)
            raise RuntimeError("Simulated storage failure")

        with patch.object(
            MediaStorageService,
            "save_media",
            side_effect=fail_after_storage
        ):

            with self.assertRaises(RuntimeError):
                self.save()

        self.assertEqual(self.counts(), [0, 0, 0])

    def test_05_duplicate_protection(self):

        self.approve()
        self.save()

        with self.assertRaises(sqlite3.IntegrityError):
            self.save()

        self.assertEqual(self.counts(), [1, 1, 1])

    def test_06_modified_script_blocked(self):

        self.approve()

        self.script["title"] = "Modified Script"

        with self.assertRaises(PermissionError):
            self.save()

        self.assertEqual(self.counts(), [0, 0, 0])

    def test_07_revoked_approval_blocked(self):

        self.approve()

        ScriptApprovalService.record_decision(
            self.document_id,
            self.script,
            "REVISE",
            2
        )

        with self.assertRaises(PermissionError):
            self.save()

        self.assertEqual(self.counts(), [0, 0, 0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
