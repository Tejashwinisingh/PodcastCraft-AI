from pathlib import Path
from tempfile import TemporaryDirectory

import pymupdf

from docx import Document
from pptx import Presentation

from agents.document_reader import DocumentReaderAgent


SAMPLE_TEXT = (
    "Artificial intelligence helps organizations "
    "automate complex business processes and improve "
    "decision making. Python is widely used for "
    "developing intelligent applications and reliable "
    "multi-agent systems with document processing, "
    "retrieval and validation capabilities."
)

SENSITIVE_TEXT = (
    "Email: demo@example.com\n"
    "Phone: +91-9876543210\n"
    "Aadhaar: 2345 6789 0123\n"
    "PAN: ABCDE1234F"
)

CONTENT = SAMPLE_TEXT + "\n\n" + SENSITIVE_TEXT

SENSITIVE_VALUES = [
    "demo@example.com",
    "+91-9876543210",
    "2345 6789 0123",
    "ABCDE1234F"
]


def run_tests():

    agent = DocumentReaderAgent()

    with TemporaryDirectory() as directory:

        root = Path(directory)

        # Create PDF

        pdf_path = root / "sample.pdf"

        with pymupdf.open() as document:

            page = document.new_page()

            page.insert_textbox(
                pymupdf.Rect(50, 50, 550, 750),
                CONTENT,
                fontsize=11
            )

            document.save(pdf_path)

        # Create Word

        word_path = root / "sample.docx"

        document = Document()
        document.add_paragraph(CONTENT)
        document.save(word_path)

        # Create TXT

        text_path = root / "sample.txt"

        text_path.write_text(
            CONTENT,
            encoding="utf-8"
        )

        # Create PowerPoint

        pptx_path = root / "sample.pptx"

        presentation = Presentation()

        slide = presentation.slides.add_slide(
            presentation.slide_layouts[1]
        )

        slide.shapes.title.text = "Artificial Intelligence"

        slide.placeholders[1].text = SAMPLE_TEXT

        slide.notes_slide.notes_text_frame.text = (
            SENSITIVE_TEXT
        )

        presentation.save(pptx_path)

        # Test all four formats

        for path in [
            pdf_path,
            word_path,
            text_path,
            pptx_path
        ]:

            original = path.read_bytes()

            result = agent.run(path)

            assert result["document_type"] == path.suffix[1:]

            assert result["privacy_report"]["enabled"]

            assert result["privacy_report"][
                "total_redactions"
            ] == 4

            assert "Artificial intelligence" in (
                result["full_text"]
            )

            for value in SENSITIVE_VALUES:

                assert value not in result["full_text"]

                for page in result["pages"]:
                    assert value not in page["text"]

            assert path.read_bytes() == original

            print(
                f"PASS: {path.suffix} extraction, "
                "privacy and original file preservation"
            )

        # Filename privacy

        private_name = root / "demo@example.com.txt"

        private_name.write_text(
            CONTENT,
            encoding="utf-8"
        )

        result = agent.run(private_name)

        assert "demo@example.com" not in result["file_name"]

        print("PASS: Filename privacy protection")

        # Invalid documents

        for filename in [
            "fake.pdf",
            "fake.docx",
            "fake.pptx",
            "unsupported.exe"
        ]:

            path = root / filename
            path.write_bytes(b"Invalid document")

            try:
                agent.run(path)

            except ValueError:
                print(f"PASS: {filename} rejected")

            else:
                raise AssertionError(
                    "Invalid document accepted"
                )

    print("\nMULTI-FORMAT PRIVACY TEST PASSED")


if __name__ == "__main__":
    run_tests()
