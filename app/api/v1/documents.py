from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.document import (
    DiffRequest,
    DiffResult,
    DocumentCreate,
    DocumentOut,
    DocumentUpdate,
    DocumentVersionOut,
    VersionCreate,
)
from app.services import document_service

router = APIRouter(prefix="/documents", tags=["Documents"])


# ── Create ────────────────────────────────────────────────────────────────────


@router.post("/", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
def create_document(payload: DocumentCreate, db: Session = Depends(get_db)):
    """Create a new document with its first version."""
    doc = document_service.create_document(db, payload)
    return doc


# ── Read ──────────────────────────────────────────────────────────────────────


@router.get("/", response_model=list[DocumentOut])
def list_documents(skip: int = 0, limit: int = 50, db: Session = Depends(get_db)):
    return document_service.list_documents(db, skip=skip, limit=limit)


@router.get("/{document_id}", response_model=DocumentOut)
def get_document(document_id: int, db: Session = Depends(get_db)):
    try:
        return document_service.get_document(db, document_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


# ── Update Title ──────────────────────────────────────────────────────────────


@router.patch("/{document_id}", response_model=DocumentOut)
def update_title(
    document_id: int, payload: DocumentUpdate, db: Session = Depends(get_db)
):
    """Update document title only — no new version is created."""
    try:
        return document_service.update_document_title(db, document_id, payload)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


# ── New Version ───────────────────────────────────────────────────────────────


@router.post(
    "/{document_id}/versions", response_model=DocumentVersionOut, status_code=201
)
def add_version(
    document_id: int, payload: VersionCreate, db: Session = Depends(get_db)
):
    """
    Save new content as a new immutable version.
    Returns 409 if content is identical to the current version.
    """
    try:
        return document_service.add_version(db, document_id, payload)
    except ValueError as e:
        detail = str(e)
        if "identical" in detail:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)
        raise HTTPException(status_code=404, detail=detail)


# ── Diff ──────────────────────────────────────────────────────────────────────


@router.post("/{document_id}/diff", response_model=DiffResult)
def diff_versions(
    document_id: int, payload: DiffRequest, db: Session = Depends(get_db)
):
    """
    Compare two versions of a document.
    Returns a structured diff with per-line change type, before/after content,
    and line numbers for both sides.
    """
    try:
        return document_service.diff_versions(
            db, document_id, payload.version_from, payload.version_to
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


# ── Delete Document ───────────────────────────────────────────────────────────


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(document_id: int, db: Session = Depends(get_db)):
    """Soft-delete the entire document and all its versions."""
    try:
        document_service.soft_delete_document(db, document_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


# ── Delete Single Version ─────────────────────────────────────────────────────


@router.delete(
    "/{document_id}/versions/{version_number}", status_code=status.HTTP_204_NO_CONTENT
)
def delete_version(
    document_id: int, version_number: int, db: Session = Depends(get_db)
):
    """
    Soft-delete a single version.
    Will refuse if it's the document's last remaining version.
    """
    try:
        document_service.soft_delete_version(db, document_id, version_number)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
