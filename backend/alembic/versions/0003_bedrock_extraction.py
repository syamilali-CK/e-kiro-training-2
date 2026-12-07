"""bedrock extraction: extraction_status, place_of_death, unreadable flag

Revision ID: 0003
Revises: 0002

downgrade() deletes rows that use the new values (place_of_death fields and flags,
unreadable flags). Back up the database before downgrading.
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

_OLD_FIELDS = "field_name IN ('full_name','ic_number','date_of_death')"
_NEW_FIELDS = "field_name IN ('full_name','ic_number','date_of_death','place_of_death')"
_OLD_KINDS = "kind IN ('missing','uncertain','mismatch')"
_NEW_KINDS = "kind IN ('missing','uncertain','mismatch','unreadable')"


def upgrade() -> None:
    op.add_column(
        "documents",
        sa.Column("extraction_status", sa.Text, nullable=False, server_default="extracted"),
    )
    op.create_check_constraint(
        "ck_documents_extraction_status",
        "documents",
        "extraction_status IN ('extracted','failed')",
    )

    op.drop_constraint("ck_document_fields_field_name", "document_fields", type_="check")
    op.create_check_constraint("ck_document_fields_field_name", "document_fields", _NEW_FIELDS)

    op.drop_constraint("ck_document_flags_field_name", "document_flags", type_="check")
    op.create_check_constraint("ck_document_flags_field_name", "document_flags", _NEW_FIELDS)
    op.drop_constraint("ck_document_flags_kind", "document_flags", type_="check")
    op.create_check_constraint("ck_document_flags_kind", "document_flags", _NEW_KINDS)


def downgrade() -> None:
    # Remove rows that the old constraints would reject.
    op.execute("DELETE FROM document_flags WHERE kind = 'unreadable' OR field_name = 'place_of_death'")
    op.execute("DELETE FROM document_fields WHERE field_name = 'place_of_death'")

    op.drop_constraint("ck_document_flags_kind", "document_flags", type_="check")
    op.create_check_constraint("ck_document_flags_kind", "document_flags", _OLD_KINDS)
    op.drop_constraint("ck_document_flags_field_name", "document_flags", type_="check")
    op.create_check_constraint("ck_document_flags_field_name", "document_flags", _OLD_FIELDS)

    op.drop_constraint("ck_document_fields_field_name", "document_fields", type_="check")
    op.create_check_constraint("ck_document_fields_field_name", "document_fields", _OLD_FIELDS)

    op.drop_constraint("ck_documents_extraction_status", "documents", type_="check")
    op.drop_column("documents", "extraction_status")
