"""Document endpoints for applicants: upload one file to a submitted case, list a case's documents.

No PUT, PATCH, DELETE or file-serving route exists. Nothing here logs file names, extracted
values, source text or IC numbers.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session as DbSession
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from app.db import get_db
from app.deps import require_role
from app.logging_utils import log_document_rejected, log_document_uploaded
from app.models import User
from app.schemas import CaseStatus, DocumentOut, Role
from app.services import case_service, document_service
from app.services.case_service import CaseNotFound
from app.services.mock_extractor import ExpectedFileError
from app.services.upload_validator import UploadRejected, validate_upload

router = APIRouter(prefix="/api", tags=["documents"])

applicant_only = require_role(Role.APPLICANT)

DOCUMENT_TYPES = ("death_certificate", "ic_copy", "other")
ALLOWED_FORM_FIELDS = {"file", "document_type"}


def _error(status_code: int, detail: str, field: str, message: str | None = None) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"detail": detail, "errors": [{"field": field, "message": message or detail}]},
    )


@router.post("/cases/{case_id}/documents", response_model=DocumentOut, status_code=201)
async def upload_document(
    case_id: uuid.UUID,
    request: Request,
    user: User = Depends(applicant_only),
    db: DbSession = Depends(get_db),
):
    # Case lookup before reading the form: 404 (missing or other owner), then 409 (not submitted).
    try:
        case = case_service.get_own(db, user, case_id)
    except CaseNotFound:
        raise HTTPException(status_code=404, detail="Case not found") from None
    if case.status == CaseStatus.DRAFT.value:
        raise HTTPException(status_code=409, detail="Documents can only be added to a submitted case")

    form = await request.form()
    try:
        raw_type = form.get("document_type")
        document_type = raw_type if isinstance(raw_type, str) else None
        if document_type not in DOCUMENT_TYPES:
            document_type = None

        unknown = [k for k in form.keys() if k not in ALLOWED_FORM_FIELDS]
        if unknown:
            log_document_rejected(case.id, document_type or "-")
            return _error(422, "Validation failed", "form", "Unexpected form field")
        if document_type is None:
            log_document_rejected(case.id, "-")
            return _error(
                422,
                "Validation failed",
                "document_type",
                "Document type must be death_certificate, ic_copy or other",
            )
        files = form.getlist("file")
        if len(files) != 1 or not isinstance(files[0], UploadFile):
            log_document_rejected(case.id, document_type)
            return _error(422, "Validation failed", "file", "Exactly one file is required")
        upload = files[0]

        try:
            content = validate_upload(upload.filename or "", upload.file)
        except UploadRejected as exc:
            log_document_rejected(case.id, document_type)
            return _error(exc.status_code, exc.message, "file")

        try:
            # Runs in a worker thread so a slow extractor call does not block the event loop.
            # The session is used by one thread at a time (awaited here), so it stays valid.
            document = await run_in_threadpool(
                document_service.create_document,
                db,
                user,
                case,
                document_type,
                upload.filename or "",
                content,
            )
        except ExpectedFileError as exc:
            log_document_rejected(case.id, document_type)
            return JSONResponse(
                status_code=503,
                content={"detail": str(exc), "errors": []},
            )

        log_document_uploaded(document.id, case.id, document_type)
        return document
    finally:
        await form.close()


@router.get("/cases/{case_id}/documents", response_model=list[DocumentOut])
def list_documents(
    case_id: uuid.UUID,
    user: User = Depends(applicant_only),
    db: DbSession = Depends(get_db),
):
    try:
        case = case_service.get_own(db, user, case_id)
    except CaseNotFound:
        raise HTTPException(status_code=404, detail="Case not found") from None
    return document_service.list_documents(db, case.id)
