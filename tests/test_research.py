from uuid import uuid4

from services.pdf_service import PDFService
from services.chunking_service import ChunkingService
from services.vector_service import VectorService
from agents.research_agent import ResearchAgent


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

        vector_service.store_chunks(
            chunks,
            document_id
        )

        agent = ResearchAgent(vector_service)

        result = agent.run(
            document_id=document_id,
            user_prompt=(
                "Explain the main topic, important facts "
                "and purpose of this document."
            )
        )

        print("\n===== RESEARCH OUTPUT =====\n")

        print(result["research_notes"])

    finally:

        vector_service.close()


if __name__ == "__main__":
    main()