class ChunkingService:

    def __init__(self, chunk_size=300, overlap=50):

        if chunk_size <= 0 or not 0 <= overlap < chunk_size:
            raise ValueError("Invalid chunk size or overlap")

        self.chunk_size = chunk_size
        self.overlap = overlap

    def create_chunks(self, document):

        chunks = []

        for page in document["pages"]:

            words = page["text"].split()
            start = 0

            while start < len(words):

                end = min(
                    start + self.chunk_size,
                    len(words)
                )

                chunk_text = " ".join(words[start:end])

                chunks.append({
                    "chunk_id": len(chunks) + 1,
                    "page_number": page["page_number"],
                    "text": chunk_text,
                    "word_count": end - start
                })

                if end == len(words):
                    break

                start = end - self.overlap

        return chunks


if __name__ == "__main__":

    from services.pdf_service import PDFService

    pdf_service = PDFService()

    document = pdf_service.extract_text(
        "uploads/sample.pdf"
    )

    chunking_service = ChunkingService()

    chunks = chunking_service.create_chunks(document)

    print("Total chunks:", len(chunks))

    for chunk in chunks:

        print("\nChunk ID:", chunk["chunk_id"])
        print("Page:", chunk["page_number"])
        print("Words:", chunk["word_count"])
        print("Content:", chunk["text"])