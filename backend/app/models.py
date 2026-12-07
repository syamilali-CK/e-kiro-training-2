"""SQLAlchemy models. Mirrors alembic/versions/0001_initial.py."""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    case,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

_UUID_DEFAULT = text("gen_random_uuid()")


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "role IN ('applicant','officer','administrator')", name="ck_users_role"
        ),
        Index("uq_users_email_lower", func.lower(text("email")), unique=True),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=_UUID_DEFAULT
    )
    email: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(Text, nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    failed_attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Session(Base):
    __tablename__ = "sessions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=_UUID_DEFAULT
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Case(Base):
    __tablename__ = "cases"
    __table_args__ = (
        CheckConstraint("status IN ('draft','submitted')", name="ck_cases_status"),
        CheckConstraint(
            "status = 'draft' OR (reference_number IS NOT NULL AND submitted_at IS NOT NULL)",
            name="ck_cases_submitted_complete",
        ),
        Index("ix_cases_created_by_created_at", "created_by", text("created_at DESC")),
        Index("ix_cases_status_submitted_at", "status", "submitted_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=_UUID_DEFAULT
    )
    reference_number: Mapped[str | None] = mapped_column(Text, unique=True)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default="draft")
    deceased_name: Mapped[str] = mapped_column(Text, nullable=False)
    deceased_ic: Mapped[str | None] = mapped_column(Text)
    date_of_death: Mapped[date | None] = mapped_column(Date)
    state_of_residence: Mapped[str | None] = mapped_column(Text)
    applicant_relationship: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    heirs: Mapped[list["DeclaredHeir"]] = relationship(
        back_populates="case",
        order_by="DeclaredHeir.position",
        cascade="all, delete-orphan",
    )
    documents: Mapped[list["Document"]] = relationship(
        back_populates="case", order_by="Document.uploaded_at.desc()"
    )


class DeclaredHeir(Base):
    __tablename__ = "declared_heirs"
    __table_args__ = (UniqueConstraint("case_id", "position", name="uq_heirs_case_position"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=_UUID_DEFAULT
    )
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str | None] = mapped_column(Text)
    relationship_: Mapped[str | None] = mapped_column("relationship", Text)

    case: Mapped[Case] = relationship(back_populates="heirs")


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint(
            "document_type IN ('death_certificate','ic_copy','other')",
            name="ck_documents_document_type",
        ),
        CheckConstraint(
            "extraction_status IN ('extracted','failed')",
            name="ck_documents_extraction_status",
        ),
        Index("ix_documents_case_id_uploaded_at", "case_id", text("uploaded_at DESC")),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=_UUID_DEFAULT
    )
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cases.id"), nullable=False
    )
    document_type: Mapped[str] = mapped_column(Text, nullable=False)
    original_filename: Mapped[str] = mapped_column(Text, nullable=False)
    storage_name: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    uploaded_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    extraction_status: Mapped[str] = mapped_column(
        Text, nullable=False, default="extracted", server_default="extracted"
    )

    case: Mapped[Case] = relationship(back_populates="documents")
    uploader: Mapped[User] = relationship()
    fields: Mapped[list["DocumentField"]] = relationship(
        back_populates="document",
        # Fixed display order: full_name, ic_number, date_of_death.
        order_by=lambda: case(
            {"full_name": 0, "ic_number": 1, "date_of_death": 2},
            value=DocumentField.field_name,
            else_=3,
        ),
    )
    flags: Mapped[list["DocumentFlag"]] = relationship(
        back_populates="document", order_by="DocumentFlag.field_name, DocumentFlag.kind"
    )


class DocumentField(Base):
    __tablename__ = "document_fields"
    __table_args__ = (
        CheckConstraint(
            "field_name IN ('full_name','ic_number','date_of_death','place_of_death')",
            name="ck_document_fields_field_name",
        ),
        CheckConstraint(
            "confidence IN ('High','Medium','Low')", name="ck_document_fields_confidence"
        ),
        UniqueConstraint("document_id", "field_name", name="uq_document_fields_doc_field"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=_UUID_DEFAULT
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id"), nullable=False
    )
    field_name: Mapped[str] = mapped_column(Text, nullable=False)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    source_text: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[str] = mapped_column(Text, nullable=False)

    document: Mapped[Document] = relationship(back_populates="fields")


class DocumentFlag(Base):
    __tablename__ = "document_flags"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('missing','uncertain','mismatch','unreadable')",
            name="ck_document_flags_kind",
        ),
        CheckConstraint(
            "field_name IN ('full_name','ic_number','date_of_death','place_of_death')",
            name="ck_document_flags_field_name",
        ),
        UniqueConstraint(
            "document_id", "kind", "field_name", name="uq_document_flags_doc_kind_field"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=_UUID_DEFAULT
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id"), nullable=False
    )
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    field_name: Mapped[str] = mapped_column(Text, nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)

    document: Mapped[Document] = relationship(back_populates="flags")


class CaseSequence(Base):
    __tablename__ = "case_sequences"

    year: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    last_value: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
