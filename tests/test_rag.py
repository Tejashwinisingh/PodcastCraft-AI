from uuid import uuid4

from services.pdf_service import PDFService
from services.chunking_service import ChunkingService
from services.vector_service import VectorService


def main():

    pdf_service = PDFService()
    chunking_service = ChunkingService()
    vector_service = VectorService()

    try:

        document = pdf_service.extract_text(
            "uploads/sample.pdf"
        )

        chunks = chunking_service.create_chunks(document)

        document_id = str(uuid4())

        print("Document:", document["file_name"])
        print("Total chunks:", len(chunks))

        vector_service.store_chunks(
            chunks,
            document_id
        )

        query = "What facilities are requested by students?"

        results = vector_service.search(
            query,
            document_id,
            limit=3
        )

        print("\nQuestion:", query)

        for result in results:

            print("\nPage:", result["page_number"])
            print("Similarity:", round(result["score"], 4))
            print("Content:", result["text"])

    finally:

        vector_service.close()


if __name__ == "__main__":
    main()