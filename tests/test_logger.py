from services.logger import log_event, logger


def main():

    document_id = "test-document-001"

    log_event(
        agent="Supervisor",
        event="Workflow started",
        status="STARTED",
        document_id=document_id
    )

    log_event(
        agent="Document Reader",
        event="PDF extraction",
        status="COMPLETED",
        document_id=document_id,
        total_pages=5
    )

    log_event(
        agent="Fact Checker",
        event="Script verification",
        status="REVIEW_REQUIRED",
        document_id=document_id
    )

    log_event(
        agent="Voice Agent",
        event="Audio generation",
        status="FAILED",
        document_id=document_id,
        error_type="TestError"
    )

    logger.complete()

    print("\nAudit logging test completed")


if __name__ == "__main__":
    main()