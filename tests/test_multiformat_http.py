import sqlite3

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pymupdf

from docx import Document
from pptx import Presentation
from fastapi.testclient import TestClient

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
                    file_path TEXT NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)

        text = (
            "Artificial intelligence enables organizations "
            "to automate complex tasks and improve business "
            "operations. Python provides useful libraries "
            "for developing reliable intelligent systems "
            "with document processing and information "
            "retrieval capabilities."
        )

        # PDF

        pdf = root / "sample.pdf"

        with pymupdf.open() as document:

            page = document.new_page()

            page.insert_textbox(
                pymupdf.Rect(50, 50, 550, 750),
                text
            )

            document.save(pdf)

        # Word

        word = root / "sample.docx"

        document = Document()
        document.add_paragraph(text)
        document.save(word)

        # TXT

        txt = root / "sample.txt"
        txt.write_text(text, encoding="utf-8")

        # PowerPoint

        pptx = root / "sample.pptx"

        presentation = Presentation()

        slide = presentation.slides.add_slide(
            presentation.slide_layouts[1]
        )

        slide.shapes.title.text = "Artificial Intelligence"
        slide.placeholders[1].text = text

        presentation.save(pptx)

        with patch.object(
            backend, "UPLOAD_DIR", uploads
        ), patch.object(
            backend,
            "get_connection",
            side_effect=lambda: sqlite3.connect(database)
        ):

            # Do not use a lifespan context:
            # prevents background worker startup.

            client = TestClient(backend.app)

            try:

                for path in [pdf, word, txt, pptx]:

                    response = client.post(
                        "/documents/register",
                        files={
                            "file": (
                                path.name,
                                path.read_bytes(),
                                "application/octet-stream"
                            )
                        }
                    )

                    assert response.status_code in (
                        200, 201
                    ), response.text

                    result = response.json()

                    assert result["status"] == "REGISTERED"

                    assert result["document_type"] == (
                        path.suffix[1:]
                    )

                    print(
                        f"PASS: {path.suffix} HTTP registration"
                    )

                before = set(uploads.iterdir())

                for filename, content, status in [
                    ("fake.pdf", b"Invalid PDF", 400),
                    ("sample.exe", b"Invalid", 415),
                    ("empty.txt", b"", 400)
                ]:

                    response = client.post(
                        "/documents/register",
                        files={
                            "file": (
                                filename,
                                content,
                                "application/octet-stream"
                            )
                        }
                    )

                    assert response.status_code == (
                        status
                    ), response.text

                    print(
                        f"PASS: {filename} rejected ({status})"
                    )

                assert set(uploads.iterdir()) == before

                print("PASS: HTTP upload cleanup")

            finally:

                client.close()

        with sqlite3.connect(database) as connection:

            count = connection.execute(
                "SELECT COUNT(*) FROM documents"
            ).fetchone()[0]

            assert count == 4

            print("PASS: Four valid database records")

    print("\nMULTI-FORMAT HTTP TEST PASSED")


if __name__ == "__main__":
    run_tests()
