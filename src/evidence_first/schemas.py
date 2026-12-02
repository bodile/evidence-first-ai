import re
from datetime import date
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StrictInt, model_validator


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class FieldName(StrEnum):
    NOTICE = "notice_period"
    FEE = "monthly_fee"
    RENEWAL = "renewal_date"


class Scope(StrEnum):
    PRIMARY = "primary"
    TRIAL = "trial"
    PILOT = "pilot"


class Status(StrEnum):
    SUPPORTED = "supported"
    INSUFFICIENT = "insufficient"
    CONFLICTING = "conflicting"


class Reason(StrEnum):
    APPLICABLE = "applicable_clause"
    SUPERSEDED = "explicit_supersession"
    MISSING = "applicable_evidence_missing"
    CONFLICT = "unresolved_disagreement"
    INCOMPLETE = "required_evidence_outside_retrieval"
    REJECTED = "proposal_failed_verification"
    UNAVAILABLE = "generator_unavailable"
    UNSUPPORTED = "question_outside_supported_forms"


class Money(Contract):
    currency: Literal["USD", "EUR"]
    minor_units: Annotated[StrictInt, Field(ge=0, le=999_999_999)]


def iso_date(value: object) -> date:
    if type(value) is date:
        return value
    if isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        return date.fromisoformat(value)
    raise ValueError("Expected an ISO calendar date")


ISODate = Annotated[date, BeforeValidator(iso_date)]
FieldValue = Annotated[StrictInt, Field(ge=1, le=999)] | Money | ISODate
Identifier = Annotated[str, Field(min_length=1, max_length=160, pattern=r"^[a-z0-9._-]+$")]
BundleID = Annotated[str, Field(min_length=1, max_length=40, pattern=r"^[a-z0-9-]+$")]
Mode = Literal["offline", "generator"]


class Citation(Contract):
    document_id: Identifier
    page_id: Identifier
    span_id: Identifier
    page_number: Annotated[StrictInt, Field(ge=1)]
    start: Annotated[StrictInt, Field(ge=0)]
    end: Annotated[StrictInt, Field(ge=1)]
    quote: Annotated[str, Field(min_length=1, max_length=12_000)]


class Context(Contract):
    bundle_id: BundleID
    scope: Scope
    as_of: ISODate


class Target(Context):
    field: FieldName


class Question(Context):
    question: Annotated[str, Field(min_length=1, max_length=200)]
    mode: Mode = "offline"


class Extraction(Context):
    mode: Mode = "offline"


class FieldResult(Contract):
    field: FieldName
    status: Status
    reason: Reason
    value: FieldValue | None
    citations: Annotated[tuple[Citation, ...], Field(max_length=5)]

    @model_validator(mode="after")
    def check_shape(self) -> "FieldResult":
        allowed_reasons = {
            Status.SUPPORTED: {Reason.APPLICABLE, Reason.SUPERSEDED},
            Status.CONFLICTING: {Reason.CONFLICT},
            Status.INSUFFICIENT: {
                Reason.MISSING,
                Reason.INCOMPLETE,
                Reason.REJECTED,
                Reason.UNAVAILABLE,
                Reason.UNSUPPORTED,
            },
        }
        if self.reason not in allowed_reasons[self.status]:
            raise ValueError("Reason is inconsistent with status")
        if self.status is Status.SUPPORTED:
            expected_type = {FieldName.NOTICE: int, FieldName.FEE: Money, FieldName.RENEWAL: date}
            if type(self.value) is not expected_type[self.field] or not self.citations:
                raise ValueError("Supported result requires a correctly typed value and citations")
        elif self.value is not None:
            raise ValueError("Only supported results have a value")
        if self.status is Status.CONFLICTING and len(self.citations) < 2:
            raise ValueError("Conflicting result requires opposing citations")
        if self.status is Status.INSUFFICIENT and self.citations:
            raise ValueError("Insufficient result cannot make a cited claim")
        if len({citation.span_id for citation in self.citations}) != len(self.citations):
            raise ValueError("Citations must be unique")
        return self


class BundleItem(Contract):
    id: BundleID
    title: str
    entity: str
    scopes: tuple[Scope, ...]


class Envelope(Contract):
    request_id: str
    index_version: str


class BundlesResponse(Envelope):
    bundles: tuple[BundleItem, ...]
    generator_configured: bool


class ReviewResponse(Envelope):
    status: Status
    context: Context
    results: tuple[FieldResult, ...]
    reason: Reason | None = None


class EvidenceResponse(Envelope):
    status: Literal["available"] = "available"
    bundle_id: BundleID
    document_key: str
    format: Literal["md", "pdf"]
    citation: Citation
    page_text: str
