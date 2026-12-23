import sqlite3
import stat

from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import UUID

import pymupdf

from docx import Document
from pptx import Presentation
from fastapi import UploadFile, HTTPException

import backend.main as backend


def run_tests():

    with TemporaryDirectory() as directory:

        root = Path(directory)

        uploads = root / "uploads"
        database = root / "test.db"

        with sqlite3.connect(database) as connection:

            connection.execute("""
                CREATE TABLE documents (
                    id TEXT PRIMARY KEY,
                    document_name TEXT NOT NULL,
                    file_path TEXT NOT NULL
                )
            """)

        # Create PDF

        pdf = root / "sample.pdf"

        with pymupdf.open() as document:

            page = document.new_page()

            page.insert_text(
                (72, 72),
                "Artificial Intelligence"
            )

            document.save(pdf)

        # Create Word

        word = root / "sample.docx"

        document = Document()
        document.add_paragraph("CrewAI and Python")
        document.save(word)

        # Create TXT

        txt = root / "sample.txt"
        txt.write_text("Agentic AI", encoding="utf-8")

        # Create PowerPoint

        pptx = root / "sample.pptx"

        presentation = Presentation()

        slide = presentation.slides.add_slide(
            presentation.slide_layouts[5]
        )

        slide.shapes.title.text = "RAG Architecture"

        presentation.save(pptx)

        with patch.object(
            backend, "UPLOAD_DIR", uploads
        ), patch.object(
            backend,
            "get_connection",
            side_effect=lambda: sqlite3.connect(database)
        ):

            for path in [pdf, word, txt, pptx]:

                file = UploadFile(
                    filename=path.name,
                    file=BytesIO(path.read_bytes())
                )

                result = backend.register_document(file)

                assert result["status"] == "REGISTERED"

                document_id = result["document_id"]

                UUID(document_id)

                assert result["document_type"] == (
                    path.suffix[1:]
                )

                with sqlite3.connect(database) as connection:

                    row = connection.execute(
                        """
                        SELECT document_name, file_path
                        FROM documents
                        WHERE id = ?
                        """,
                        (document_id,)
                    ).fetchone()

                assert row is not None
                assert row[0] == path.name

                stored = Path(row[1])

                assert stored.parent == uploads
                assert stored.suffix == path.suffix
                assert stored.stem == document_id

                assert stored.read_bytes() == (
                    path.read_bytes()
                )

                assert stat.S_IMODE(
                    stored.stat().st_mode
                ) == 0o600

                assert file.file.closed

                print(
                    f"PASS: {path.suffix} registration"
                )

            # Filename privacy

            file = UploadFile(
                filename="demo@example.com.txt",
                file=BytesIO(b"Sample content")
            )

            result = backend.register_document(file)

            assert "demo@example.com" not in (
                result["document_name"]
            )

            with sqlite3.connect(database) as connection:

                row = connection.execute(
                    """
                    SELECT document_name
                    FROM documents
                    WHERE id = ?
                    """,
                    (result["document_id"],)
                ).fetchone()

            assert row[0] == result["document_name"]

            print("PASS: Registration metadata privacy")

            # Invalid upload

            before = set(uploads.iterdir())

            file = UploadFile(
                filename="fake.pdf",
                file=BytesIO(b"Invalid PDF")
            )

            try:
                backend.register_document(file)

            except HTTPException as error:

                assert error.status_code == 400

                print("PASS: Invalid registration rejected")

            else:
                raise AssertionError(
                    "Invalid document registered"
                )

            assert file.file.closed
            assert set(uploads.iterdir()) == before

            print("PASS: Invalid registration cleanup")

            # Simulate database failure

            with patch.object(
                backend,
                "get_connection",
                side_effect=RuntimeError(
                    "Simulated database failure"
                )
            ):

                file = UploadFile(
                    filename="sample.txt",
                    file=BytesIO(b"Sample content")
                )

                try:
                    backend.register_document(file)

                except RuntimeError:
                    print("PASS: Database failure handled")

                else:
                    raise AssertionError(
                        "Expected database failure"
                    )

                assert set(uploads.iterdir()) == before
                assert file.file.closed

                print("PASS: Failed registration cleanup")

        with sqlite3.connect(database) as connection:

            count = connection.execute(
                "SELECT COUNT(*) FROM documents"
            ).fetchone()[0]

            assert count == 5

            print("PASS: Exactly five valid records stored")

            integrity = connection.execute(
                "PRAGMA integrity_check"
            ).fetchone()[0]

            assert integrity == "ok"

            print("PASS: SQLite integrity verified")

    print("\nDOCUMENT REGISTRATION TEST PASSED")


if __name__ == "__main__":
    run_tests()
