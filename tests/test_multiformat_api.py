import stat

from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pymupdf

from docx import Document
from pptx import Presentation
from fastapi import UploadFile, HTTPException

import backend.main as backend


def run_tests():

    with TemporaryDirectory() as directory:

        root = Path(directory)
        uploads = root / "uploads"

        # Create test documents

        pdf = root / "sample.pdf"

        with pymupdf.open() as document:
            page = document.new_page()
            page.insert_text(
                (72, 72),
                "Artificial Intelligence and Python"
            )
            document.save(pdf)

        word = root / "sample.docx"

        document = Document()
        document.add_paragraph("Agentic AI with CrewAI")
        document.save(word)

        txt = root / "sample.txt"
        txt.write_text(
            "Python and artificial intelligence",
            encoding="utf-8"
        )

        pptx = root / "sample.pptx"

        presentation = Presentation()

        slide = presentation.slides.add_slide(
            presentation.slide_layouts[5]
        )

        slide.shapes.title.text = "RAG Architecture"

        presentation.save(pptx)

        with patch.object(
            backend, "UPLOAD_DIR", uploads
        ):

            with patch.object(
                backend.job_repository,
                "create_job",
                side_effect=lambda **kwargs: kwargs
            ):

                for path in [pdf, word, txt, pptx]:

                    file = UploadFile(
                        filename=path.name,
                        file=BytesIO(path.read_bytes())
                    )

                    result = backend.submit_job(
                        file,
                        "Create an educational podcast",
                        5
                    )

                    stored = Path(result["file_path"])

                    assert stored.exists()
                    assert stored.parent == uploads
                    assert stored.suffix == path.suffix

                    assert stored.read_bytes() == (
                        path.read_bytes()
                    )

                    assert stat.S_IMODE(
                        stored.stat().st_mode
                    ) == 0o600

                    assert file.file.closed

                    print(
                        f"PASS: {path.suffix} job upload"
                    )

                # Filename privacy

                file = UploadFile(
                    filename="demo@example.com.txt",
                    file=BytesIO(b"Sample document")
                )

                result = backend.submit_job(
                    file,
                    "Create podcast",
                    5
                )

                assert "demo@example.com" not in (
                    result["document_name"]
                )

                print("PASS: Filename privacy")

                # Invalid uploads

                before = set(uploads.iterdir())

                for filename, content, status in [
                    ("fake.pdf", b"Invalid PDF", 400),
                    ("fake.docx", b"Invalid Word", 400),
                    ("fake.pptx", b"Invalid PPTX", 400),
                    ("sample.exe", b"Invalid", 415),
                    ("empty.txt", b"", 400)
                ]:

                    file = UploadFile(
                        filename=filename,
                        file=BytesIO(content)
                    )

                    try:

                        backend.submit_job(
                            file,
                            "Create podcast",
                            5
                        )

                    except HTTPException as error:

                        assert error.status_code == status

                        print(
                            f"PASS: {filename} rejected"
                        )

                    else:
                        raise AssertionError(
                            "Invalid document accepted"
                        )

                    assert file.file.closed

                assert set(uploads.iterdir()) == before

                print("PASS: Invalid upload cleanup")

            # Simulate database failure

            with patch.object(
                backend.job_repository,
                "create_job",
                side_effect=RuntimeError(
                    "Simulated database failure"
                )
            ):

                before = set(uploads.iterdir())

                file = UploadFile(
                    filename="sample.txt",
                    file=BytesIO(b"Sample content")
                )

                try:

                    backend.submit_job(
                        file,
                        "Create podcast",
                        5
                    )

                except RuntimeError:
                    print("PASS: Database failure handled")

                else:
                    raise AssertionError(
                        "Expected database failure"
                    )

                assert set(uploads.iterdir()) == before

                assert file.file.closed

                print("PASS: Failed job file cleanup")

    print("\nMULTI-FORMAT JOB UPLOAD TEST PASSED")


if __name__ == "__main__":
    run_tests()
