"""Case endpoints for applicants and the officer work queue.

Logging: the service logs event names and ids only; this router logs nothing that
contains request bodies or IC numbers.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session as DbSession

from app.clock import Clock, get_clock
from app.db import get_db
from app.deps import require_role
from app.models import User
from app.schemas import (
    CaseIn,
    CaseOut,
    CaseStatus,
    CaseSummary,
    DocumentOut,
    OfficerCaseInfo,
    OfficerCaseOut,
    QueueItem,
    Role,
)
from app.services import case_service, document_service
from app.services.case_service import CaseNotEditable, CaseNotFound

router = APIRouter(prefix="/api", tags=["cases"])

applicant_only = require_role(Role.APPLICANT)
officer_only = require_role(Role.OFFICER)


def _save(db: DbSession, user: User, case_id: uuid.UUID | None, body: CaseIn, clock: Clock):
    try:
        return case_service.save(db, user, case_id, body, clock.now())
    except CaseNotFound:
        raise HTTPException(status_code=404, detail="Case not found") from None
    except CaseNotEditable:
        raise HTTPException(status_code=409, detail="Case can no longer be edited") from None


@router.post("/cases", response_model=CaseOut, status_code=201)
def create_case(
    body: CaseIn,
    user: User = Depends(applicant_only),
    db: DbSession = Depends(get_db),
    clock: Clock = Depends(get_clock),
):
    return _save(db, user, None, body, clock)


@router.put("/cases/{case_id}", response_model=CaseOut)
def update_case(
    case_id: uuid.UUID,
    body: CaseIn,
    user: User = Depends(applicant_only),
    db: DbSession = Depends(get_db),
    clock: Clock = Depends(get_clock),
):
    return _save(db, user, case_id, body, clock)


@router.get("/cases", response_model=list[CaseSummary])
def list_cases(user: User = Depends(applicant_only), db: DbSession = Depends(get_db)):
    return case_service.list_own(db, user)


@router.get("/cases/{case_id}", response_model=CaseOut)
def get_case(
    case_id: uuid.UUID,
    user: User = Depends(applicant_only),
    db: DbSession = Depends(get_db),
):
    try:
        return case_service.get_own(db, user, case_id)
    except CaseNotFound:
        raise HTTPException(status_code=404, detail="Case not found") from None


@router.get("/work-queue", response_model=list[QueueItem])
def get_work_queue(user: User = Depends(officer_only), db: DbSession = Depends(get_db)):
    return case_service.work_queue(db)


@router.get("/work-queue/{case_id}", response_model=OfficerCaseOut)
def get_work_queue_case(
    case_id: uuid.UUID,
    user: User = Depends(officer_only),
    db: DbSession = Depends(get_db),
):
    try:
        case, applicant_name = case_service.get_for_officer(db, case_id)
    except CaseNotFound:
        raise HTTPException(status_code=404, detail="Case not found") from None
    return OfficerCaseOut(
        case=OfficerCaseInfo(
            id=case.id,
            reference_number=case.reference_number,
            status=CaseStatus(case.status),
            deceased_name=case.deceased_name,
            deceased_ic=case.deceased_ic,
            applicant_name=applicant_name,
        ),
        documents=[
            DocumentOut.model_validate(d) for d in document_service.list_documents(db, case.id)
        ],
    )
