from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field

# ── Version Schemas ──────────────────────────────────────────────────────────


class VersionCreate(BaseModel):
    content: str = Field(
        ..., min_length=1, description="Full text content of this version"
    )
    created_by: str = Field(
        ..., min_length=1, max_length=256, description="Author / user identifier"
    )
    change_summary: str | None = Field(
        None, description="Optional human note about this change"
    )


class DocumentVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    document_id: int
    version_number: int
    content: str
    created_by: str
    created_at: datetime
    change_summary: str | None
    is_deleted: bool


# ── Document Schemas ─────────────────────────────────────────────────────────


class DocumentCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=512)
    content: str = Field(..., min_length=1, description="Initial document content")
    created_by: str = Field(..., min_length=1, max_length=256)
    change_summary: str | None = None


class DocumentUpdate(BaseModel):
    """Patch the document title only — does NOT create a new version."""

    title: str = Field(..., min_length=1, max_length=512)


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    created_at: datetime
    updated_at: datetime
    is_deleted: bool
    versions: list[DocumentVersionOut] = []


# ── Diff Schemas ─────────────────────────────────────────────────────────────


class LineChangeType(str, Enum):
    added = "added"
    removed = "removed"
    replaced = "replaced"
    unchanged = "unchanged"


class DiffLine(BaseModel):
    change_type: LineChangeType
    line_number_before: int | None = None
    line_number_after: int | None = None
    content_before: str | None = None
    content_after: str | None = None


class DiffResult(BaseModel):
    document_id: int
    version_from: int
    version_to: int
    is_identical: bool
    change_ratio: float = Field(description="Fraction of lines that changed (0.0–1.0)")
    summary: str
    lines: list[DiffLine]


class DiffRequest(BaseModel):
    version_from: int = Field(..., description="version_number to compare FROM")
    version_to: int = Field(..., description="version_number to compare TO")
