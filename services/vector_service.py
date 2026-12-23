from uuid import uuid4

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    VectorParams,
    PointStruct,
    Filter,
    FieldCondition,
    MatchValue
)

from backend.config import QDRANT_PATH
from services.embedding_service import EmbeddingService


class VectorService:

    def __init__(self):

        self.client = QdrantClient(path=QDRANT_PATH)
        self.embedding_service = EmbeddingService()
        self.collection_name = "podcast_documents"

    def create_collection(self, vector_size=768):

        if not self.client.collection_exists(
            self.collection_name
        ):

            self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=VectorParams(
                    size=vector_size,
                    distance=Distance.COSINE
                )
            )

            print("Collection created successfully")

    def store_chunks(self, chunks, document_id):

        if not chunks:
            raise ValueError("No chunks to store")

        points = []

        for chunk in chunks:

            embedding = (
                self.embedding_service.generate_embedding(
                    chunk["text"]
                )
            )

            self.create_collection(len(embedding))

            point = PointStruct(
                id=str(uuid4()),
                vector=embedding,
                payload={
                    "document_id": document_id,
                    "chunk_id": chunk["chunk_id"],
                    "page_number": chunk["page_number"],
                    "text": chunk["text"]
                }
            )

            points.append(point)

        self.client.upsert(
            collection_name=self.collection_name,
            points=points,
            wait=True
        )

        print(f"Stored {len(points)} chunks in Qdrant")

    def search(self, query, document_id, limit=5):

        query_vector = (
            self.embedding_service.generate_embedding(
                query,
                is_query=True
            )
        )

        results = self.client.query_points(
            collection_name=self.collection_name,
            query=query_vector,
            query_filter=Filter(
                must=[
                    FieldCondition(
                        key="document_id",
                        match=MatchValue(value=document_id)
                    )
                ]
            ),
            limit=limit,
            with_payload=True
        ).points

        return [
            {
                "text": result.payload["text"],
                "page_number": result.payload["page_number"],
                "score": result.score
            }
            for result in results
        ]

    def close(self):

        self.client.close()