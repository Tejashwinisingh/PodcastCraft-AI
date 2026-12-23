import os

from pathlib import Path
from uuid import UUID, uuid4

from services.document_service import DocumentService


BASE_DIR = Path(__file__).resolve().parent.parent


class DocumentStorageService:

    MAX_FILE_MB = 10

    def __init__(self, storage_dir=None):

        self.storage_dir = Path(
            storage_dir or BASE_DIR / "uploads"
        )

        self.storage_dir.mkdir(
            mode=0o700,
            parents=True,
            exist_ok=True
        )

        if self.storage_dir.is_symlink():
            raise ValueError("Invalid storage directory.")

        self.storage_dir.chmod(0o700)

    def save_document(
        self,
        filename,
        content,
        document_id=None
    ):

        extension = Path(filename).suffix.lower()

        if extension not in DocumentService.SUPPORTED_FORMATS:
            raise ValueError("Unsupported document format.")

        if not isinstance(content, bytes):
            raise TypeError("Document content must be bytes.")

        if not content:
            raise ValueError("Document is empty.")

        if len(content) > self.MAX_FILE_MB * 1024 * 1024:
            raise ValueError("Document exceeds upload limit.")

        document_id = (
            str(UUID(str(document_id)))
            if document_id is not None
            else str(uuid4())
        )

        path = self.storage_dir / (
            document_id + extension
        )

        flags = (
            os.O_WRONLY
            | os.O_CREAT
            | os.O_EXCL
            | os.O_NOFOLLOW
        )

        fd = os.open(path, flags, 0o600)

        try:

            with os.fdopen(fd, "wb") as file:

                file.write(content)
                file.flush()

                os.fsync(file.fileno())

            from agents.document_reader import (
                DocumentReaderAgent
            )

            DocumentReaderAgent().validate_file(path)

        except BaseException:

            path.unlink(missing_ok=True)
            raise

        return {
            "document_id": document_id,
            "file_path": str(path),
            "document_type": extension[1:],
            "size_bytes": len(content)
        }
