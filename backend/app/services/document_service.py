"""Document service: stores one upload, its extracted fields and its flags atomically.

Nothing here logs file names, field values, source text or IC numbers.
"""

import os
import uuid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession
from sqlalchemy.orm import selectinload

from app.config import get_settings
from app.models import Case, Document, DocumentField, DocumentFlag, User
from app.logging_utils import log_extraction_failed
from app.services import check_engine
from app.services.extractor import ExtractionFailed, get_extractor

MAX_FILENAME_LENGTH = 255


def create_document(
    db: DbSession,
    user: User,
    case: Case,
    document_type: str,
    filename: str,
    content: bytes,
) -> Document:
    """Extract, check and store a document. Commits on success; rolls back and cleans up on failure."""
    settings = get_settings()
    upload_dir = Path(settings.UPLOAD_DIR)
    tmp_path = None
    final_path = None
    try:
        extractor = get_extractor()
        failure_reason = None
        try:
            extracted = extractor.extract_document(filename, content)
        except ExtractionFailed as exc:
            failure_reason = exc.reason
            extracted = []
        if failure_reason is None:
            flags = check_engine.run_checks(
                document_type,
                {f.field_name: (f.value, f.source_text, f.confidence) for f in extracted},
                case,
            )
        else:
            flags = []

        storage_name = uuid.uuid4().hex
        final_path = upload_dir / storage_name
        if final_path.resolve().parent != upload_dir.resolve():
            raise RuntimeError("Storage path is outside the upload directory.")
        tmp_path = final_path.with_name(storage_name + ".tmp")

        document = Document(
            case_id=case.id,
            document_type=document_type,
            original_filename=filename[:MAX_FILENAME_LENGTH],
            storage_name=storage_name,
            size_bytes=len(content),
            uploaded_by=user.id,
            extraction_status="failed" if failure_reason is not None else "extracted",
        )
        document.fields = [
            DocumentField(
                field_name=f.field_name,
                value=f.value or "",
                source_text=f.source_text or "",
                confidence=f.confidence,
            )
            for f in extracted
        ]
        document.flags = [
            DocumentFlag(kind=fl.kind, field_name=fl.field_name, message=fl.message)
            for fl in flags
        ]
        db.add(document)
        db.flush()

        upload_dir.mkdir(parents=True, exist_ok=True)
        with open(tmp_path, "wb") as fh:
            fh.write(content)
        os.replace(tmp_path, final_path)

        db.commit()
        if failure_reason is not None:
            log_extraction_failed(document.id, case.id, extractor.provider, failure_reason)
        return document
    except BaseException:
        for p in (tmp_path, final_path):
            if p is not None:
                try:
                    os.remove(p)
                except OSError:
                    pass
        db.rollback()
        raise


def list_documents(db: DbSession, case_id: uuid.UUID) -> list[Document]:
    """Documents of a case, newest first, with fields and flags loaded."""
    stmt = (
        select(Document)
        .where(Document.case_id == case_id)
        .options(selectinload(Document.fields), selectinload(Document.flags))
        .order_by(Document.uploaded_at.desc(), Document.id.desc())
    )
    return list(db.execute(stmt).scalars().all())
