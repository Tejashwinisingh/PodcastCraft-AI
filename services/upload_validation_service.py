from pathlib import Path

from fastapi import HTTPException, UploadFile

from services.document_service import DocumentService
from backend.config import MAX_UPLOAD_MB


class UploadValidationService:

    MAX_BYTES = MAX_UPLOAD_MB * 1024 * 1024

    def validate_filename(self, filename):

        if not filename:
            raise HTTPException(
                status_code=400,
                detail="Document filename is required."
            )

        extension = Path(filename).suffix.lower()

        if extension not in DocumentService.SUPPORTED_FORMATS:
            raise HTTPException(
                status_code=415,
                detail="Supported formats: PDF, DOCX, TXT, PPTX."
            )

        return extension

    def read_upload(self, file: UploadFile):

        self.validate_filename(file.filename)

        file.file.seek(0)

        content = file.file.read(self.MAX_BYTES + 1)

        if not content:
            raise HTTPException(
                status_code=400,
                detail="Uploaded document is empty."
            )

        if len(content) > self.MAX_BYTES:
            raise HTTPException(
                status_code=413,
                detail=f"Maximum upload size is {MAX_UPLOAD_MB} MB."
            )

        return content
