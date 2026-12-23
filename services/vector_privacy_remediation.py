import json
import math
import argparse

from pathlib import Path
from qdrant_client import QdrantClient
from qdrant_client.models import PointStruct

from backend.config import QDRANT_PATH
from services.privacy_service import PrivacyService
from services.embedding_service import EmbeddingService


class VectorPrivacyRemediation:

    COLLECTION = "podcast_documents"

    def run(self, apply=False):

        privacy = PrivacyService()

        if not Path(QDRANT_PATH).is_dir():
            raise FileNotFoundError("Qdrant storage not found")

        client = QdrantClient(path=QDRANT_PATH)

        report = {
            "mode": "APPLY" if apply else "DRY_RUN",
            "chunks_scanned": 0,
            "affected_chunks": 0,
            "unchanged_chunks": 0,
            "sensitive_matches": 0,
            "embeddings_prepared": 0,
            "updated_chunks": 0
        }

        try:

            if not client.collection_exists(self.COLLECTION):
                raise RuntimeError("Collection not found")

            info = client.get_collection(self.COLLECTION)

            vector_size = info.config.params.vectors.size

            pending = []
            offset = None

            while True:

                points, next_offset = client.scroll(
                    collection_name=self.COLLECTION,
                    limit=100,
                    offset=offset,
                    with_payload=True,
                    with_vectors=False
                )

                for point in points:

                    report["chunks_scanned"] += 1

                    payload = dict(point.payload or {})

                    text = payload.get("text")

                    if not isinstance(text, str):
                        raise ValueError("Invalid chunk payload")

                    result = privacy.sanitize_text(text)

                    count = result["total_redactions"]

                    if not count:

                        report["unchanged_chunks"] += 1

                        continue

                    report["affected_chunks"] += 1
                    report["sensitive_matches"] += count

                    sanitized = result["text"]

                    if privacy.contains_sensitive_data(sanitized):
                        raise RuntimeError("Sanitization failed")

                    payload["text"] = sanitized

                    pending.append((point.id, payload))

                if next_offset is None:
                    break

                offset = next_offset

            if apply and pending:

                embedding_service = EmbeddingService()

                updates = []

                for point_id, payload in pending:

                    vector = embedding_service.generate_embedding(
                        payload["text"]
                    )

                    if len(vector) != vector_size:
                        raise ValueError("Vector dimension mismatch")

                    if not all(math.isfinite(v) for v in vector):
                        raise ValueError("Invalid embedding values")

                    updates.append(
                        PointStruct(
                            id=point_id,
                            vector=vector,
                            payload=payload
                        )
                    )

                    report["embeddings_prepared"] += 1

                # Write only after every embedding is prepared.
                client.upsert(
                    collection_name=self.COLLECTION,
                    points=updates,
                    wait=True
                )

                report["updated_chunks"] = len(updates)

            report["status"] = "COMPLETED"

            return report

        finally:

            client.close()


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--apply",
        action="store_true"
    )

    args = parser.parse_args()

    service = VectorPrivacyRemediation()

    report = service.run(apply=args.apply)

    print(json.dumps(report, indent=4))

    print("\nVECTOR REMEDIATION CHECK COMPLETED")
