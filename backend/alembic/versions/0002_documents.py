"""documents, document_fields, document_flags

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

_UUID_DEFAULT = sa.text("gen_random_uuid()")


def upgrade() -> None:
    op.create_table(
        "documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=_UUID_DEFAULT),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("cases.id"), nullable=False),
        sa.Column("document_type", sa.Text, nullable=False),
        sa.Column("original_filename", sa.Text, nullable=False),
        sa.Column("storage_name", sa.Text, nullable=False, unique=True),
        sa.Column("size_bytes", sa.Integer, nullable=False),
        sa.Column("uploaded_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "document_type IN ('death_certificate','ic_copy','other')",
            name="ck_documents_document_type",
        ),
    )
    op.create_index(
        "ix_documents_case_id_uploaded_at", "documents", ["case_id", sa.text("uploaded_at DESC")]
    )

    op.create_table(
        "document_fields",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=_UUID_DEFAULT),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("documents.id"), nullable=False),
        sa.Column("field_name", sa.Text, nullable=False),
        sa.Column("value", sa.Text, nullable=False),
        sa.Column("source_text", sa.Text, nullable=False),
        sa.Column("confidence", sa.Text, nullable=False),
        sa.CheckConstraint(
            "field_name IN ('full_name','ic_number','date_of_death')",
            name="ck_document_fields_field_name",
        ),
        sa.CheckConstraint(
            "confidence IN ('High','Medium','Low')", name="ck_document_fields_confidence"
        ),
        sa.UniqueConstraint("document_id", "field_name", name="uq_document_fields_doc_field"),
    )

    op.create_table(
        "document_flags",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=_UUID_DEFAULT),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("documents.id"), nullable=False),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("field_name", sa.Text, nullable=False),
        sa.Column("message", sa.Text, nullable=False),
        sa.CheckConstraint(
            "kind IN ('missing','uncertain','mismatch')", name="ck_document_flags_kind"
        ),
        sa.CheckConstraint(
            "field_name IN ('full_name','ic_number','date_of_death')",
            name="ck_document_flags_field_name",
        ),
        sa.UniqueConstraint("document_id", "kind", "field_name", name="uq_document_flags_doc_kind_field"),
    )


def downgrade() -> None:
    op.drop_table("document_flags")
    op.drop_table("document_fields")
    op.drop_index("ix_documents_case_id_uploaded_at", table_name="documents")
    op.drop_table("documents")
