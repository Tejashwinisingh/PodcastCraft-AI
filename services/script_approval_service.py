import hashlib
import json
from contextlib import closing

from backend.schemas import PodcastScript
from services.database import get_connection


class ScriptApprovalService:

    @staticmethod
    def hash_script(script):
        validated = PodcastScript.model_validate(script)

        canonical = json.dumps(
            validated.model_dump(mode="json"),
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":")
        )

        return hashlib.sha256(
            canonical.encode("utf-8")
        ).hexdigest()

    @classmethod
    def record_decision(
        cls,
        document_id,
        script,
        decision,
        attempt,
        approval_method=None
    ):
        if decision not in (
            "APPROVED",
            "REVISE",
            "HUMAN_REVIEW"
        ):
            raise ValueError("Invalid approval decision")

        script_hash = cls.hash_script(script)

        if decision == "APPROVED":
            method = approval_method or "FACT_CHECK"
            if method not in ("FACT_CHECK", "HUMAN_REVIEW"):
                raise ValueError("Invalid approval method")
        else:
            if approval_method is not None:
                raise ValueError(
                    "Only approved decisions have an approval method"
                )
            method = None

        with closing(get_connection()) as conn:
            with conn:
                conn.execute("""
                    INSERT INTO script_approvals (
                        document_id,
                        script_hash,
                        decision,
                        attempt,
                        approval_method
                    )
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(
                        document_id, script_hash
                    )
                    DO UPDATE SET
                        decision = excluded.decision,
                        attempt = excluded.attempt,
                        approval_method =
                            excluded.approval_method,
                        created_at = CURRENT_TIMESTAMP
                """, (
                    str(document_id),
                    script_hash,
                    decision,
                    attempt,
                    method
                ))

        return script_hash

    @classmethod
    def is_approved(
        cls,
        document_id,
        script,
        approval_method="FACT_CHECK"
    ):
        if approval_method not in ("FACT_CHECK", "HUMAN_REVIEW"):
            return False

        script_hash = cls.hash_script(script)

        with closing(get_connection()) as conn:
            row = conn.execute("""
                SELECT decision
                FROM script_approvals
                WHERE document_id = ?
                AND script_hash = ?
                AND decision = 'APPROVED'
                AND approval_method = ?
            """, (
                str(document_id),
                script_hash,
                approval_method
            )).fetchone()

        return row is not None
