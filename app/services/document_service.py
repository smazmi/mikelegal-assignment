"""
Document Service
================
All business logic lives here — routers stay thin.
"""

from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.models.document import Document, DocumentVersion
from app.schemas.document import DocumentCreate, DocumentUpdate, VersionCreate
from app.services.diff_service import compute_diff, is_significant_change
from app.workers.tasks import enqueue_notification

# ── Helpers ──────────────────────────────────────────────────────────────────


def _get_active_document(db: Session, document_id: int) -> Document:
    doc = (
        db.query(Document)
        .filter(
            Document.id == document_id,
            Document.is_deleted.is_(False),
        )
        .first()
    )
    if not doc:
        raise ValueError(f"Document {document_id} not found or has been deleted.")
    return doc


def _get_version_by_number(
    db: Session, doc: Document, version_number: int
) -> DocumentVersion:
    version = (
        db.query(DocumentVersion)
        .filter(
            DocumentVersion.document_id == doc.id,
            DocumentVersion.version_number == version_number,
            DocumentVersion.is_deleted.is_(False),
        )
        .first()
    )
    if not version:
        raise ValueError(f"Version {version_number} not found for document {doc.id}.")
    return version


def _next_version_number(db: Session, document_id: int) -> int:
    from sqlalchemy import func

    result = (
        db.query(func.max(DocumentVersion.version_number))
        .filter(DocumentVersion.document_id == document_id)
        .scalar()
    )
    return (result or 0) + 1


# ── Public API ────────────────────────────────────────────────────────────────


def create_document(db: Session, payload: DocumentCreate) -> Document:
    doc = Document(title=payload.title)
    db.add(doc)
    db.flush()  # get doc.id before committing

    version = DocumentVersion(
        document_id=doc.id,
        version_number=1,
        content=payload.content,
        created_by=payload.created_by,
        change_summary=payload.change_summary,
    )
    db.add(version)
    db.commit()
    db.refresh(doc)
    return doc


def add_version(
    db: Session, document_id: int, payload: VersionCreate
) -> DocumentVersion:
    doc = _get_active_document(db, document_id)
    latest = doc.latest_version

    # Guard: identical content → no new version created
    if latest and latest.content == payload.content:
        raise ValueError(
            "The submitted content is identical to the current version. "
            "No new version was created."
        )

    next_num = _next_version_number(db, document_id)
    new_version = DocumentVersion(
        document_id=doc.id,
        version_number=next_num,
        content=payload.content,
        created_by=payload.created_by,
        change_summary=payload.change_summary,
    )
    db.add(new_version)
    db.commit()
    db.refresh(new_version)

    # Fire background notification if change is significant
    if latest:
        diff = compute_diff(
            doc_id=doc.id,
            version_from=latest.version_number,
            version_to=new_version.version_number,
            text_before=latest.content,
            text_after=new_version.content,
        )
        if is_significant_change(
            diff.change_ratio, settings.significant_change_threshold
        ):
            enqueue_notification(
                document_id=doc.id,
                document_title=doc.title,
                version_number=new_version.version_number,
                changed_by=payload.created_by,
                change_ratio=diff.change_ratio,
                summary=diff.summary,
            )

    return new_version


def update_document_title(
    db: Session, document_id: int, payload: DocumentUpdate
) -> Document:
    """Updates only the title — never touches version history."""
    doc = _get_active_document(db, document_id)
    doc.title = payload.title
    doc.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(doc)
    return doc


def get_document(db: Session, document_id: int) -> Document:
    return _get_active_document(db, document_id)


def list_documents(db: Session, skip: int = 0, limit: int = 50) -> list[Document]:
    return (
        db.query(Document)
        .filter(Document.is_deleted.is_(False))
        .order_by(Document.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


def soft_delete_document(db: Session, document_id: int) -> None:
    """Soft-delete the whole document and all its versions."""
    doc = _get_active_document(db, document_id)
    doc.is_deleted = True
    for v in doc.versions:
        v.is_deleted = True
    db.commit()


def soft_delete_version(db: Session, document_id: int, version_number: int) -> None:
    """
    Soft-delete a single version.
    Refuses to delete the only remaining version (would leave document empty).
    """
    doc = _get_active_document(db, document_id)
    active_versions = [v for v in doc.versions if not v.is_deleted]

    if len(active_versions) <= 1:
        raise ValueError(
            "Cannot delete the only remaining version of a document. "
            "Delete the entire document instead."
        )

    version = _get_version_by_number(db, doc, version_number)
    version.is_deleted = True
    db.commit()


def diff_versions(db: Session, document_id: int, version_from: int, version_to: int):
    doc = _get_active_document(db, document_id)
    v_from = _get_version_by_number(db, doc, version_from)
    v_to = _get_version_by_number(db, doc, version_to)

    return compute_diff(
        doc_id=doc.id,
        version_from=v_from.version_number,
        version_to=v_to.version_number,
        text_before=v_from.content,
        text_after=v_to.content,
    )
