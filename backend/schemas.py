from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from backend.config import MAX_DURATION_MINUTES, MAX_PROMPT_CHARS


class Dialogue(BaseModel):

    # Whitespace-only text now fails min_length instead of passing.
    model_config = ConfigDict(str_strip_whitespace=True)

    speaker: Literal["Alex", "Sarah"]

    text: str = Field(min_length=1, max_length=4000)


class PodcastScript(BaseModel):

    model_config = ConfigDict(str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=200)

    dialogue: list[Dialogue] = Field(min_length=2)


class FactCheckResult(BaseModel):

    approved: bool

    issues: list[str]

    corrected_script: PodcastScript


# ----------------------------------------------------------------------
# Request models for the n8n agent endpoints
# ----------------------------------------------------------------------

class DocumentReaderRequest(BaseModel):

    document_id: UUID


class ResearchRequest(BaseModel):

    document_id: UUID
    user_prompt: str = Field(min_length=1, max_length=MAX_PROMPT_CHARS)
    duration: int = Field(5, ge=1, le=MAX_DURATION_MINUTES)


class ScriptRequest(BaseModel):

    voice_mode: Literal["male", "female", "dual"] = "dual"

    document_id: UUID
    research_notes: str = Field(min_length=1, max_length=60000)
    user_prompt: str = Field(min_length=1, max_length=MAX_PROMPT_CHARS)
    duration: int = Field(5, ge=1, le=MAX_DURATION_MINUTES)

    # Fact-checker issues from a previous attempt (REVISE path).
    feedback: list[str] = Field(default_factory=list, max_length=20)


class FactCheckRequest(BaseModel):

    voice_mode: Literal["male", "female", "dual"] = "dual"

    document_id: UUID
    script: PodcastScript

    # 1-based fact-check pass, tracked by n8n.
    attempt: int = Field(1, ge=1, le=10)


class HumanReviewApprovalRequest(BaseModel):

    script: PodcastScript


class VoiceRequest(BaseModel):

    voice_mode: Literal["male", "female", "dual"] = "dual"

    document_id: UUID
    script: PodcastScript
    duration: int = Field(5, ge=1, le=MAX_DURATION_MINUTES)
    approval_method: Literal["FACT_CHECK", "HUMAN_REVIEW"]

class PrivacySanitizeRequest(BaseModel):

    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid"
    )

    text: str = Field(
        min_length=1,
        max_length=MAX_PROMPT_CHARS
    )
