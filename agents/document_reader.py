from pathlib import Path
from zipfile import ZipFile, is_zipfile

from loguru import logger

from services.document_service import DocumentService
from services.privacy_service import PrivacyService


class DocumentReaderAgent:

    MAX_FILE_MB = 50
    MAX_UNCOMPRESSED_MB = 200
    MAX_ARCHIVE_ENTRIES = 10000
    MIN_WORDS = 30

    def __init__(self):

        self.document_service = DocumentService()
        self.privacy_service = PrivacyService()

    def validate_file(self, file_path):

        path, extension = (
            self.document_service.validate_file(file_path)
        )

        size_mb = path.stat().st_size / (1024 * 1024)

        if size_mb > self.MAX_FILE_MB:
            raise ValueError("Document exceeds size limit.")

        if extension == ".pdf":

            with path.open("rb") as file:

                if file.read(5) != b"%PDF-":
                    raise ValueError("Invalid PDF document.")

        elif extension in (".docx", ".pptx"):

            if not is_zipfile(path):
                raise ValueError("Invalid Office document.")

            with ZipFile(path) as archive:

                entries = archive.infolist()

                if len(entries) > self.MAX_ARCHIVE_ENTRIES:
                    raise ValueError("Too many archive entries.")

                total_size = sum(
                    entry.file_size for entry in entries
                )

                if total_size > (
                    self.MAX_UNCOMPRESSED_MB * 1024 * 1024
                ):
                    raise ValueError(
                        "Document exceeds decompression limit."
                    )

                names = set(archive.namelist())

                required = (
                    "word/document.xml"
                    if extension == ".docx"
                    else "ppt/presentation.xml"
                )

                if required not in names:
                    raise ValueError(
                        "Document content does not match format."
                    )

                if "[Content_Types].xml" not in names:
                    raise ValueError("Invalid Office package.")

        return path, extension

    def run(self, file_path):

        path, extension = self.validate_file(file_path)

        logger.info(
            "[Document Reader] Processing {} document",
            extension
        )

        document = self.document_service.extract_document(path)

        for key in (
            "file_name",
            "total_pages",
            "pages",
            "full_text"
        ):
            if key not in document:
                raise ValueError(
                    f"Extraction result missing '{key}'."
                )

        word_count = len(document["full_text"].split())

        if word_count < self.MIN_WORDS:
            raise ValueError(
                "Document must contain at least "
                f"{self.MIN_WORDS} readable words."
            )

        total_redactions = 0

        for page in document["pages"]:

            result = self.privacy_service.sanitize_text(
                page["text"]
            )

            page["text"] = result["text"]

            total_redactions += result["total_redactions"]

        document["full_text"] = "\n\n".join(
            page["text"] for page in document["pages"]
        )

        filename_result = self.privacy_service.sanitize_text(
            document["file_name"]
        )

        document["file_name"] = filename_result["text"]

        total_redactions += filename_result["total_redactions"]

        document["document_type"] = extension[1:]

        document["privacy_report"] = {
            "enabled": True,
            "total_redactions": total_redactions
        }

        logger.info(
            "[Document Reader] Extracted {} source units, "
            "{} words",
            document["total_pages"],
            word_count
        )

        logger.info(
            "[Document Reader] Privacy filtering completed: "
            "{} redactions",
            total_redactions
        )

        return document
