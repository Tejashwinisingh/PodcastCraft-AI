from contextlib import nullcontext
from unittest.mock import patch
from uuid import uuid4

from backend.main import execute_document_reader
from backend.schemas import DocumentReaderRequest

document_id = uuid4()

sample = {
    "file_name": "private@example.com.txt",
    "file_path": "/private/uploads/document.txt",
    "document_type": "txt",
    "total_pages": 1,
    "pages": [{
        "page_number": 1,
        "text": "Safe document content.",
        "internal_path": "/private/uploads"
    }],
    "full_text": "Safe document content.",
    "privacy_report": {
        "enabled": True,
        "total_redactions": 1
    },
    "unexpected_field": "Private metadata"
}

with patch(
    "backend.main.load_document_row",
    return_value={}
), patch(
    "backend.main.extract_document",
    return_value=sample
), patch(
    "backend.main.exclusive",
    return_value=nullcontext()
):
    result = execute_document_reader(
        DocumentReaderRequest(document_id=document_id)
    )

assert result["status"] == "COMPLETED"
print("PASS: Agent execution status")

assert result["document_id"] == str(document_id)
print("PASS: Document identification")

assert result["document_type"] == "txt"
print("PASS: Document type preserved")

assert "file_name" not in result
print("PASS: Filename excluded")

assert "file_path" not in result
print("PASS: Internal file path excluded")

assert "unexpected_field" not in result
print("PASS: Unexpected metadata excluded")

assert "internal_path" not in result["pages"][0]
print("PASS: Nested page metadata excluded")

assert result["full_text"] == sample["full_text"]
print("PASS: Document content preserved")

assert result["privacy_report"] == sample["privacy_report"]
print("PASS: Privacy report preserved")

print("\nAll 9 response filtering tests passed.")
