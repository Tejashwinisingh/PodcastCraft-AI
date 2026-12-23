import pymupdf
from pathlib import Path


class PDFService:

    def extract_text(self, file_path):

        path = Path(file_path)

        if not path.is_file():
            raise FileNotFoundError("PDF file not found")

        if path.suffix.lower() != ".pdf":
            raise ValueError("Only PDF files are supported")

        pages = []

        with pymupdf.open(path) as document:

            for page_number, page in enumerate(document, start=1):

                text = page.get_text().strip()

                if text:
                    pages.append({
                        "page_number": page_number,
                        "text": text
                    })

            total_pages = len(document)

        if not pages:
            raise ValueError("No readable text found in PDF")

        return {
            "file_name": path.name,
            "total_pages": total_pages,
            "pages": pages,
            "full_text": "\n\n".join(
                page["text"] for page in pages
            )
        }