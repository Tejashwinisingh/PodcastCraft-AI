import json

from pathlib import Path
from qdrant_client import QdrantClient

from backend.config import QDRANT_PATH
from services.privacy_service import PrivacyService


class VectorPrivacyAudit:

    COLLECTION = "podcast_documents"

    def run(self):

        privacy = PrivacyService()

        if not Path(QDRANT_PATH).is_dir():
            raise FileNotFoundError("Qdrant storage not found")

        client = QdrantClient(path=QDRANT_PATH)

        report = {
            "collection": self.COLLECTION,
            "chunks_scanned": 0,
            "affected_chunks": 0,
            "affected_documents": 0,
            "sensitive_matches": 0,
            "categories": {
                category: 0
                for category in privacy.PATTERNS
            }
        }

        affected_documents = set()

        try:

            if not client.collection_exists(self.COLLECTION):
                report["status"] = "COLLECTION_NOT_FOUND"
                return report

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

                    payload = point.payload or {}
                    text = payload.get("text", "")

                    result = privacy.sanitize_text(text)

                    report["chunks_scanned"] += 1

                    count = result["total_redactions"]

                    if count:

                        report["affected_chunks"] += 1
                        report["sensitive_matches"] += count

                        document_id = payload.get("document_id")

                        if document_id:
                            affected_documents.add(document_id)

                    for category, count in result["redactions"].items():

                        report["categories"][category] += count

                if next_offset is None:
                    break

                offset = next_offset

            report["affected_documents"] = len(
                affected_documents
            )

            report["status"] = "COMPLETED"

            return report

        finally:

            client.close()


if __name__ == "__main__":

    audit = VectorPrivacyAudit()

    print(json.dumps(audit.run(), indent=4))

    print("\nQDRANT PRIVACY AUDIT FINISHED")
