from pathlib import Path

from services.pdf_service import PDFService


class DocumentService:

    SUPPORTED_FORMATS = {
        ".pdf": "PDF",
        ".docx": "Word",
        ".txt": "Text",
        ".pptx": "PowerPoint",
    }

    def __init__(self):
        self.pdf_service = PDFService()

    def validate_file(self, file_path):

        path = Path(file_path)

        if not path.is_file():
            raise FileNotFoundError(
                "Document not found."
            )

        extension = path.suffix.lower()

        if extension not in self.SUPPORTED_FORMATS:
            raise ValueError(
                "Unsupported document format."
            )

        if path.stat().st_size == 0:
            raise ValueError(
                "Document is empty."
            )

        return path, extension

    def get_supported_formats(self):
        return dict(self.SUPPORTED_FORMATS)

    def extract_document(self, file_path):

        path, extension = self.validate_file(file_path)

        if extension == ".pdf":
            return self.extract_pdf(path)

        elif extension == ".docx":
            return self.extract_word(path)

        elif extension == ".txt":
            return self.extract_text(path)

        elif extension == ".pptx":
            return self.extract_powerpoint(path)

    def extract_pdf(self, path):
        return self.pdf_service.extract_text(path)

    def extract_word(self, path):

        from docx import Document

        document = Document(str(path))
        blocks = []

        for paragraph in document.paragraphs:

            text = paragraph.text.strip()

            if text:
                blocks.append(text)

        for table in document.tables:

            for row in table.rows:

                cells = [
                    cell.text.strip()
                    for cell in row.cells
                ]

                text = " | ".join(cells)

                if any(cells):
                    blocks.append(text)

        full_text = "\n\n".join(blocks)

        if not full_text.strip():
            raise ValueError(
                "No readable text found in Word document."
            )

        return {
            "file_name": path.name,
            "total_pages": 1,
            "pages": [
                {
                    "page_number": 1,
                    "text": full_text
                }
            ],
            "full_text": full_text
        }

    def extract_text(self, path):

        try:
            full_text = path.read_text(
                encoding="utf-8-sig"
            ).strip()

        except UnicodeDecodeError:
            raise ValueError(
                "Unsupported text file encoding."
            ) from None

        if not full_text:
            raise ValueError(
                "No readable text found in TXT document."
            )

        if "\x00" in full_text:
            raise ValueError(
                "Invalid plain text document."
            )

        return {
            "file_name": path.name,
            "total_pages": 1,
            "pages": [
                {
                    "page_number": 1,
                    "text": full_text
                }
            ],
            "full_text": full_text
        }

    def extract_powerpoint(self, path):

        from pptx import Presentation

        presentation = Presentation(str(path))

        pages = []

        for number, slide in enumerate(
            presentation.slides, start=1
        ):

            blocks = []

            for shape in slide.shapes:

                if shape.has_text_frame:

                    text = shape.text.strip()

                    if text:
                        blocks.append(text)

                if shape.has_table:

                    for row in shape.table.rows:

                        cells = [
                            cell.text.strip()
                            for cell in row.cells
                        ]

                        if any(cells):
                            blocks.append(
                                " | ".join(cells)
                            )

            if slide.has_notes_slide:

                notes_frame = (
                    slide.notes_slide.notes_text_frame
                )

                if notes_frame is not None:

                    notes = notes_frame.text.strip()

                    if notes:
                        blocks.append(
                            "Speaker notes: " + notes
                        )

            text = "\n\n".join(blocks)

            if text.strip():

                pages.append({
                    "page_number": number,
                    "text": text
                })

        if not pages:
            raise ValueError(
                "No readable text found in PowerPoint."
            )

        return {
            "file_name": path.name,
            "total_pages": len(presentation.slides),
            "pages": pages,
            "full_text": "\n\n".join(
                page["text"] for page in pages
            )
        }
