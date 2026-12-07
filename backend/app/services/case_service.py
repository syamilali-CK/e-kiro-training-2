"""Case create/update/submit, reference numbers and queries. Framework-free.

The router maps `CaseNotFound` to 404 and `CaseNotEditable` to 409.
`save` runs in one transaction and commits (or rolls back) before returning.
"""

import logging
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session as DbSession
from sqlalchemy.orm import selectinload

from app.config import get_settings
from app.models import Case, CaseSequence, DeclaredHeir, User
from app.schemas import CaseIn, CaseStatus, QueueItem

logger = logging.getLogger(__name__)


class CaseNotFound(Exception):
    """Case does not exist or belongs to another user (both map to 404)."""


class CaseNotEditable(Exception):
    """Case is no longer a draft (409)."""


def next_reference(db: DbSession, year: int) -> str:
    """Allocate the next `EF-{year}-{n:04d}` inside the caller's transaction.

    The UPDATE holds a row lock until the transaction ends, so concurrent submits queue
    up, and a rolled-back submit releases its number.
    """
    db.execute(
        pg_insert(CaseSequence)
        .values(year=year, last_value=0)
        .on_conflict_do_nothing(index_elements=["year"])
    )
    value = db.execute(
        update(CaseSequence)
        .where(CaseSequence.year == year)
        .values(last_value=CaseSequence.last_value + 1)
        .returning(CaseSequence.last_value)
    ).scalar_one()
    return f"EF-{year}-{value:04d}"


def _apply(case: Case, payload: CaseIn) -> None:
    """Copy payload fields. Never touches created_by or created_at."""
    case.deceased_name = payload.deceased_name
    case.deceased_ic = payload.deceased_ic
    case.date_of_death = payload.date_of_death
    case.state_of_residence = payload.state_of_residence.value if payload.state_of_residence else None
    case.applicant_relationship = (
        payload.applicant_relationship.value if payload.applicant_relationship else None
    )


def _new_heirs(payload: CaseIn) -> list[DeclaredHeir]:
    return [
        DeclaredHeir(
            position=index,
            name=heir.name,
            relationship_=heir.relationship.value if heir.relationship else None,
        )
        for index, heir in enumerate(payload.heirs)
    ]


def save(
    db: DbSession,
    user: User,
    case_id: uuid.UUID | None,
    payload: CaseIn,
    now: datetime,
) -> Case:
    """Create (`case_id` None) or update a draft; submit when `payload.submit`.

    Raises CaseNotFound (not owner or missing) before CaseNotEditable (not a draft).
    """
    try:
        if case_id is None:
            case = Case(
                status=CaseStatus.DRAFT.value,
                created_by=user.id,  # from the session user, never from the body
                created_at=now,
                updated_at=now,
            )
            _apply(case, payload)
            case.heirs = _new_heirs(payload)
            db.add(case)
        else:
            case = db.execute(
                select(Case)
                .where(Case.id == case_id, Case.created_by == user.id)
                .with_for_update()
            ).scalar_one_or_none()
            if case is None:
                raise CaseNotFound()
            if case.status != CaseStatus.DRAFT.value:
                raise CaseNotEditable()
            _apply(case, payload)
            case.updated_at = now
            # Replace heirs as a set. Delete first: the unit of work would otherwise
            # insert new rows before deleting old ones and hit the (case_id, position) key.
            db.execute(DeclaredHeir.__table__.delete().where(DeclaredHeir.case_id == case.id))
            db.expire(case, ["heirs"])
            case.heirs = _new_heirs(payload)

        db.flush()

        if payload.submit:
            year = now.astimezone(ZoneInfo(get_settings().APP_TIMEZONE)).year
            case.reference_number = next_reference(db, year)
            case.status = CaseStatus.SUBMITTED.value
            case.submitted_at = now
            db.flush()

        db.commit()
    except BaseException:
        db.rollback()
        raise

    logger.info(
        "event=case_%s case_id=%s user_id=%s",
        "submitted" if payload.submit else "saved",
        case.id,
        user.id,
    )
    return case


def list_own(db: DbSession, user: User) -> list[Case]:
    """Own cases, newest first."""
    return list(
        db.execute(
            select(Case)
            .where(Case.created_by == user.id)
            .order_by(Case.created_at.desc(), Case.id)
        ).scalars()
    )


def get_own(db: DbSession, user: User, case_id: uuid.UUID) -> Case:
    """One own case with heirs; CaseNotFound for a missing or foreign case."""
    case = db.execute(
        select(Case)
        .where(Case.id == case_id, Case.created_by == user.id)
        .options(selectinload(Case.heirs))
    ).scalar_one_or_none()
    if case is None:
        raise CaseNotFound()
    return case


def work_queue(db: DbSession) -> list[QueueItem]:
    """Submitted cases, oldest submission first."""
    rows = db.execute(
        select(Case, User.name)
        .join(User, User.id == Case.created_by)
        .where(Case.status == CaseStatus.SUBMITTED.value)
        .order_by(Case.submitted_at.asc(), Case.reference_number.asc())
    ).all()
    return [
        QueueItem(
            id=case.id,
            reference_number=case.reference_number,
            deceased_name=case.deceased_name,
            applicant_name=applicant_name,
            status=CaseStatus(case.status),
            submitted_at=case.submitted_at,
        )
        for case, applicant_name in rows
    ]


def get_for_officer(db: DbSession, case_id: uuid.UUID) -> tuple[Case, str]:
    """A non-draft case and its applicant's name; CaseNotFound for a draft or unknown id."""
    row = db.execute(
        select(Case, User.name)
        .join(User, User.id == Case.created_by)
        .where(Case.id == case_id, Case.status != CaseStatus.DRAFT.value)
    ).first()
    if row is None:
        raise CaseNotFound()
    return row[0], row[1]
