import stat

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

import pymupdf

from docx import Document
from pptx import Presentation
from fastapi.testclient import TestClient

import backend.main as backend


def mock_create_job(**kwargs):

    return {
        "id": str(uuid4()),
        **kwargs,
        "status": "QUEUED",
        "current_stage": "QUEUED",
        "result": None,
        "error": None,
        "created_at": "2026-12-12T00:00:00",
        "started_at": None,
        "completed_at": None
    }


def run_tests():

    with TemporaryDirectory() as directory:

        root = Path(directory)
        uploads = root / "uploads"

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
            backend.job_repository,
            "create_job",
            side_effect=mock_create_job
        ) as repository:

            client = TestClient(backend.app)

            try:

                for path in [pdf, word, txt, pptx]:

                    response = client.post(
                        "/jobs",
                        files={
                            "file": (
                                path.name,
                                path.read_bytes(),
                                "application/octet-stream"
                            )
                        },
                        data={
                            "user_prompt": "Create a podcast",
                            "duration": "5"
                        }
                    )

                    assert response.status_code == 202, (
                        response.text
                    )

                    result = response.json()

                    assert "file_path" not in result
                    assert str(uploads) not in response.text

                    stored = Path(
                        repository.call_args.kwargs[
                            "file_path"
                        ]
                    )

                    assert stored.exists()
                    assert stored.suffix == path.suffix

                    assert stat.S_IMODE(
                        stored.stat().st_mode
                    ) == 0o600

                    print(
                        f"PASS: {path.suffix} HTTP job upload"
                    )

                assert repository.call_count == 4

                print("PASS: Four jobs submitted")
                print("PASS: Secure file permissions")
                print("PASS: Internal paths hidden")

                before = set(uploads.iterdir())

                for filename, content, prompt, status in [
                    (
                        "fake.pdf",
                        b"Invalid PDF",
                        "Create podcast",
                        400
                    ),
                    (
                        "sample.exe",
                        b"Invalid",
                        "Create podcast",
                        415
                    ),
                    (
                        "empty.txt",
                        b"",
                        "Create podcast",
                        400
                    ),
                    (
                        "sample.txt",
                        b"Sample content",
                        "   ",
                        400
                    )
                ]:

                    response = client.post(
                        "/jobs",
                        files={
                            "file": (
                                filename,
                                content,
                                "application/octet-stream"
                            )
                        },
                        data={
                            "user_prompt": prompt,
                            "duration": "5"
                        }
                    )

                    assert response.status_code == status, (
                        response.text
                    )

                    print(
                        f"PASS: Invalid request rejected "
                        f"({status})"
                    )

                assert set(uploads.iterdir()) == before
                assert repository.call_count == 4

                print("PASS: Invalid upload cleanup")
                print("PASS: No invalid jobs created")

            finally:

                client.close()

    print("\nJOB HTTP INTEGRATION TEST PASSED")


if __name__ == "__main__":
    run_tests()
