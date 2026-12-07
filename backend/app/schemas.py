"""Pydantic request/response models."""

import uuid
from datetime import date, datetime
from email.utils import parseaddr
from enum import StrEnum
from typing import Annotated, Any

from zoneinfo import ZoneInfo

from email_validator import EmailNotValidError, validate_email

from pydantic import (
    AfterValidator,
    AliasChoices,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
    computed_field,
    field_validator,
    model_validator,
)
from pydantic_core import InitErrorDetails, PydanticCustomError

# --------------------------------------------------------------------------- enums


class State(StrEnum):
    JOHOR = "Johor"
    KEDAH = "Kedah"
    KELANTAN = "Kelantan"
    MELAKA = "Melaka"
    NEGERI_SEMBILAN = "Negeri Sembilan"
    PAHANG = "Pahang"
    PERAK = "Perak"
    PERLIS = "Perlis"
    PULAU_PINANG = "Pulau Pinang"
    SABAH = "Sabah"
    SARAWAK = "Sarawak"
    SELANGOR = "Selangor"
    TERENGGANU = "Terengganu"
    KUALA_LUMPUR = "Kuala Lumpur"
    LABUAN = "Labuan"
    PUTRAJAYA = "Putrajaya"


class Relationship(StrEnum):
    SPOUSE = "spouse"
    SON = "son"
    DAUGHTER = "daughter"
    FATHER = "father"
    MOTHER = "mother"
    BROTHER = "brother"
    SISTER = "sister"
    GRANDFATHER = "grandfather"
    GRANDMOTHER = "grandmother"
    GRANDSON = "grandson"
    GRANDDAUGHTER = "granddaughter"
    OTHER = "other"


class CaseStatus(StrEnum):
    DRAFT = "draft"
    SUBMITTED = "submitted"


STATUS_LABELS: dict[str, str] = {
    CaseStatus.DRAFT: "Draft",
    CaseStatus.SUBMITTED: "Submitted - awaiting documents",
}

IC_PATTERN = r"^\d{6}-\d{2}-\d{4}$"
MAX_HEIRS = 50

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


def today_in_app_tz() -> date:
    """Today's calendar date in APP_TIMEZONE (imported lazily so tests can patch it)."""
    from datetime import datetime as _dt

    from app.config import get_settings

    return _dt.now(ZoneInfo(get_settings().APP_TIMEZONE)).date()


# --------------------------------------------------------------------------- requests


class HeirIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    relationship: Relationship | None = None


class CaseIn(BaseModel):
    """Create/update body. `submit=False` applies draft rules, `submit=True` strict rules."""

    model_config = ConfigDict(extra="forbid")

    submit: bool = False
    deceased_name: Name
    deceased_ic: Annotated[str, Field(pattern=IC_PATTERN)] | None = None
    date_of_death: date | None = None
    state_of_residence: State | None = None
    applicant_relationship: Relationship | None = None
    heirs: Annotated[list[HeirIn], Field(max_length=MAX_HEIRS)] = Field(default_factory=list)

    @field_validator("date_of_death")
    @classmethod
    def _not_in_future(cls, value: date | None) -> date | None:
        if value is not None and value > today_in_app_tz():
            raise PydanticCustomError(
                "date_in_future", "Date of death cannot be later than today"
            )
        return value

    @model_validator(mode="after")
    def _strict_rules(self) -> "CaseIn":
        if not self.submit:
            return self

        missing = PydanticCustomError("missing", "This field is required")
        errors: list[InitErrorDetails] = []

        for field in (
            "deceased_ic",
            "date_of_death",
            "state_of_residence",
            "applicant_relationship",
        ):
            if getattr(self, field) is None:
                errors.append(
                    InitErrorDetails(type=missing, loc=(field,), input=None)
                )

        if len(self.heirs) < 1:
            errors.append(
                InitErrorDetails(
                    type=PydanticCustomError(
                        "too_short", "At least one heir is required"
                    ),
                    loc=("heirs",),
                    input=self.heirs,
                )
            )
        for index, heir in enumerate(self.heirs):
            for field in ("name", "relationship"):
                if getattr(heir, field) is None:
                    errors.append(
                        InitErrorDetails(type=missing, loc=("heirs", index, field), input=None)
                    )

        if errors:
            raise ValidationError.from_exception_data(type(self).__name__, errors)
        return self

    @model_validator(mode="wrap")
    @classmethod
    def _merge_field_and_strict_errors(cls, data: Any, handler: Any) -> "CaseIn":
        """Report field-level errors and strict missing-field errors in one pass.

        Pydantic skips `after` validators when a field fails, so a submit with a bad IC
        and a missing state would only name the IC. On failure, add the missing-field
        errors derived from the raw input for locations not already reported.
        """
        try:
            return handler(data)
        except ValidationError as exc:
            errors: list[InitErrorDetails] = [
                InitErrorDetails(
                    type=PydanticCustomError(err["type"], err["msg"]),
                    loc=tuple(err["loc"]),
                    input=err.get("input"),
                )
                for err in exc.errors(include_url=False, include_context=False)
            ]
            if isinstance(data, dict) and data.get("submit") is True:
                seen = {tuple(e["loc"]) for e in errors}
                missing = PydanticCustomError("missing", "This field is required")

                def add(loc: tuple, error_type: PydanticCustomError = missing) -> None:
                    if loc not in seen:
                        seen.add(loc)
                        errors.append(InitErrorDetails(type=error_type, loc=loc, input=None))

                for field in (
                    "deceased_ic",
                    "date_of_death",
                    "state_of_residence",
                    "applicant_relationship",
                ):
                    if data.get(field) is None:
                        add((field,))
                heirs = data.get("heirs")
                if heirs is None or (isinstance(heirs, list) and len(heirs) < 1):
                    add(
                        ("heirs",),
                        PydanticCustomError("too_short", "At least one heir is required"),
                    )
                elif isinstance(heirs, list):
                    for index, heir in enumerate(heirs):
                        if isinstance(heir, dict):
                            for field in ("name", "relationship"):
                                if heir.get(field) is None:
                                    add(("heirs", index, field))
            raise ValidationError.from_exception_data(cls.__name__, errors) from None


# --------------------------------------------------------------------------- responses


class _Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class _HasStatus(_Out):
    status: CaseStatus

    @computed_field  # type: ignore[prop-decorator]
    @property
    def status_label(self) -> str:
        return STATUS_LABELS[self.status]


class HeirOut(_Out):
    name: str | None = None
    relationship: Relationship | None = Field(
        default=None, validation_alias=AliasChoices("relationship_", "relationship")
    )


class CaseOut(_HasStatus):
    id: uuid.UUID
    reference_number: str | None = None
    deceased_name: str
    deceased_ic: str | None = None
    date_of_death: date | None = None
    state_of_residence: State | None = None
    applicant_relationship: Relationship | None = None
    heirs: list[HeirOut] = []
    created_at: datetime
    updated_at: datetime
    submitted_at: datetime | None = None


class CaseSummary(_HasStatus):
    """List item for an applicant. Carries no IC number."""

    id: uuid.UUID
    reference_number: str | None = None
    deceased_name: str
    created_at: datetime
    submitted_at: datetime | None = None


class QueueItem(_HasStatus):
    """Officer work queue item. Carries no IC number."""

    id: uuid.UUID
    reference_number: str
    deceased_name: str
    applicant_name: str
    submitted_at: datetime


# --------------------------------------------------------------------------- documents

DOCUMENT_TYPE_LABELS: dict[str, str] = {
    "death_certificate": "Death certificate",
    "ic_copy": "IC copy",
    "other": "Other",
}

FIELD_LABELS: dict[str, str] = {
    "full_name": "Full name",
    "ic_number": "IC number",
    "date_of_death": "Date of death",
    "place_of_death": "Place of death",
}

EXTRACTION_FAILED_NOTICE = "Extraction failed, officer to review"


class FieldOut(_Out):
    field_name: str
    value: str
    source_text: str
    confidence: str

    @computed_field  # type: ignore[prop-decorator]
    @property
    def label(self) -> str:
        return FIELD_LABELS.get(self.field_name, self.field_name)


class FlagOut(_Out):
    kind: str
    field_name: str
    message: str


class DocumentOut(_Out):
    """Document with extracted fields and flags. Carries no storage name or uploader id."""

    id: uuid.UUID
    case_id: uuid.UUID
    document_type: str
    original_filename: str
    uploaded_at: datetime
    extraction_status: str = "extracted"
    fields: list[FieldOut] = []
    flags: list[FlagOut] = []

    @computed_field  # type: ignore[prop-decorator]
    @property
    def extraction_notice(self) -> str | None:
        return EXTRACTION_FAILED_NOTICE if self.extraction_status == "failed" else None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def document_type_label(self) -> str:
        return DOCUMENT_TYPE_LABELS.get(self.document_type, self.document_type)


class OfficerCaseInfo(_HasStatus):
    id: uuid.UUID
    reference_number: str | None = None
    deceased_name: str
    deceased_ic: str | None = None
    applicant_name: str


class OfficerCaseOut(_Out):
    case: OfficerCaseInfo
    documents: list[DocumentOut] = []


# --------------------------------------------------------------------------- auth


class Role(StrEnum):
    APPLICANT = "applicant"
    OFFICER = "officer"
    ADMINISTRATOR = "administrator"


def _check_email(value: str) -> str:
    # test_environment=True accepts reserved domains such as example.com (fictional data).
    try:
        return validate_email(parseaddr(value)[1], check_deliverability=False, test_environment=True).normalized
    except EmailNotValidError as exc:
        raise ValueError(str(exc)) from exc


class LoginIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: Annotated[str, AfterValidator(_check_email)]
    password: Annotated[str, Field(min_length=1, max_length=1024)]


class UserOut(_Out):
    id: uuid.UUID
    name: str
    email: str
    role: Role
