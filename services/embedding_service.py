from ollama import Client
from backend.config import (
    OLLAMA_BASE_URL,
    EMBEDDING_MODEL
)


class EmbeddingService:

    def __init__(self):
        self.client = Client(host=OLLAMA_BASE_URL)
        self.model = EMBEDDING_MODEL

    def generate_embedding(self, text, is_query=False):

        if not text.strip():
            raise ValueError("Text cannot be empty")

        prefix = (
            "search_query: "
            if is_query
            else "search_document: "
        )

        response = self.client.embed(
            model=self.model,
            input=prefix + text
        )

        return response.embeddings[0]


if __name__ == "__main__":

    service = EmbeddingService()

    text = "Students need refrigerator and geyser facilities."

    embedding = service.generate_embedding(text)

    print("Text:", text)
    print("Vector dimensions:", len(embedding))
    print("First 10 values:", embedding[:10])
    print("Embedding generated successfully")