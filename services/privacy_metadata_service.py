import json


class PrivacyMetadataService:

    REVIEW_REASON = (
        "Historical privacy remediation requires "
        "script revalidation and audio regeneration."
    )

    def prepare_job_changes(self, row, changes):

        changes = dict(changes)

        result = json.loads(
            changes.get("result")
            or row["result"]
            or "{}"
        )

        if not isinstance(result, dict):
            raise ValueError("Invalid job result structure")

        result["status"] = "REVIEW_REQUIRED"

        result["privacy_review_required"] = True

        result["privacy_review_reason"] = self.REVIEW_REASON

        result["fact_check"] = {
            "approved": False,
            "issues": [self.REVIEW_REASON],
            "method": "PRIVACY_REVALIDATION_REQUIRED"
        }

        for field in (
            "audio",
            "audio_url",
            "download_url",
            "duration_report",
            "duration_warning",
            "audio_duration_report",
            "audio_duration_warning"
        ):
            result.pop(field, None)

        changes["result"] = json.dumps(
            result,
            ensure_ascii=False
        )

        changes["status"] = "REVIEW_REQUIRED"
        changes["current_stage"] = "REVIEW_REQUIRED"

        return changes

    def prepare_podcast_changes(self, changes):

        changes = dict(changes)

        changes.update({
            "status": "REVIEW_REQUIRED",
            "audio_path": "",
            "total_segments": 0,
            "actual_duration_seconds": None,
            "duration_report": None,
            "audio_duration_report": None,
            "duration_warning": None,
            "audio_duration_warning": self.REVIEW_REASON
        })

        return changes
