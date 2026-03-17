from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, event
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Document(Base):
    """
    Represents a legal document entity (the "folder").
    Metadata lives here; content lives in DocumentVersion.
    """

    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    versions: Mapped[list["DocumentVersion"]] = relationship(
        "DocumentVersion",
        back_populates="document",
        order_by="DocumentVersion.version_number",
        cascade="all, delete-orphan",
    )

    @property
    def latest_version(self) -> "DocumentVersion | None":
        active = [v for v in self.versions if not v.is_deleted]
        return active[-1] if active else None


class DocumentVersion(Base):
    """
    Immutable snapshot of document content at a point in time.
    Versions are NEVER updated after creation — only soft-deleted.
    """

    __tablename__ = "document_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    document_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[str] = mapped_column(String(256), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    change_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    document: Mapped["Document"] = relationship("Document", back_populates="versions")


# Prevent any UPDATE on content once a version row is created.
# This is a database-level guard for data integrity.
@event.listens_for(DocumentVersion, "before_update")
def _block_content_mutation(mapper, connection, target):
    history = (
        target.__history_manager__ if hasattr(target, "__history_manager__") else None
    )
    # Use SQLAlchemy's inspection to detect if 'content' changed
    from sqlalchemy import inspect as sa_inspect

    insp = sa_inspect(target)
    content_hist = insp.attrs.content.history
    if content_hist.deleted:  # means it was modified
        raise ValueError(
            "DocumentVersion.content is immutable and cannot be changed after creation."
        )
