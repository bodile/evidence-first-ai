import re
from dataclasses import dataclass
from datetime import date

from .index import Index
from .ingest import Passage
from .schemas import FieldName, FieldResult, FieldValue, Money, Reason, Scope, Status, Target

HEADER = re.compile(
    r"(?P<key>[A-Z][0-9]{2})\. From (?P<start>[0-9]{4}-[0-9]{2}-[0-9]{2})"
    r"(?: until (?P<end>[0-9]{4}-[0-9]{2}-[0-9]{2}))?, "
    r"(?P<entity>[A-Za-z][A-Za-z ]{0,79})'s (?P<scope>primary|trial|pilot) (?P<body>.+)"
)
REPLACES = re.compile(r"\. This clause supersedes ([A-Z][0-9]{2})\.$")
NOTICE = re.compile(r"(?:notice period|cancellation notice) is (not )?([1-9][0-9]{0,2}) calendar days\.")
FEE = re.compile(r"(?:monthly fee|recurring charge) is (not )?(USD|EUR) ([0-9]{1,7}\.[0-9]{2})\.")
RENEWAL = re.compile(
    r"(renewal date is |renewal date is not |service renews on |service does not renew on )"
    r"([0-9]{4}-[0-9]{2}-[0-9]{2})\."
)


@dataclass(frozen=True)
class Clause:
    passage: Passage
    key: str
    field: FieldName
    entity: str
    scope: Scope
    start: date
    end: date | None
    affirmative: bool
    value: FieldValue
    replaces: str | None

    def applies(self, entity: str, target: Target) -> bool:
        return (
            self.entity == entity
            and self.field == target.field
            and self.scope == target.scope
            and self.start <= target.as_of
            and (self.end is None or target.as_of < self.end)
        )

    def can_replace(self, previous: "Clause") -> bool:
        return (
            self.passage.document_key == "amendment"
            and self.affirmative
            and previous.affirmative
            and (self.entity, self.field, self.scope) == (previous.entity, previous.field, previous.scope)
            and previous.start < self.start
            and (previous.end is None or self.start < previous.end)
        )


@dataclass(frozen=True)
class Proof:
    status: Status
    reason: Reason
    value: FieldValue | None
    clauses: tuple[Clause, ...] = ()


def parse_value(body: str) -> tuple[FieldName, bool, FieldValue]:
    if match := NOTICE.fullmatch(body):
        return FieldName.NOTICE, match[1] is None, int(match[2])
    if match := FEE.fullmatch(body):
        return (
            FieldName.FEE,
            match[1] is None,
            Money(currency=match[2], minor_units=int(match[3].replace(".", ""))),
        )
    if match := RENEWAL.fullmatch(body):
        return FieldName.RENEWAL, "not " not in match[1], date.fromisoformat(match[2])
    raise ValueError("Unsupported operative clause field or value")


def parse_clause(passage: Passage) -> Clause | None:
    if not passage.operative:
        return None
    match = HEADER.fullmatch(passage.citation.quote)
    if match is None:
        raise ValueError("Malformed operative clause")
    start = date.fromisoformat(match["start"])
    end = date.fromisoformat(match["end"]) if match["end"] else None
    if end is not None and end <= start:
        raise ValueError("Invalid clause interval")
    body = match["body"]
    replacement = REPLACES.search(body)
    field, affirmative, value = parse_value(
        body if replacement is None else body[: replacement.start() + 1]
    )
    return Clause(
        passage,
        match["key"],
        field,
        match["entity"],
        Scope(match["scope"]),
        start,
        end,
        affirmative,
        value,
        replacement[1] if replacement else None,
    )


def resolve(clauses: tuple[Clause, ...], entity: str, target: Target) -> Proof:
    by_key = {clause.key: clause for clause in clauses}
    # Validate references in date order. Invalid targets cannot confer authority on a replacement.
    valid = {}
    for clause in sorted(clauses, key=lambda item: (item.start, item.key)):
        if clause.replaces is None or (
            (previous := valid.get(clause.replaces)) is not None and clause.can_replace(previous)
        ):
            valid[clause.key] = clause

    active = {key: clause for key, clause in valid.items() if clause.applies(entity, target)}
    replaced = {clause.replaces for clause in active.values() if clause.replaces in active}
    effective = [clause for key, clause in active.items() if key not in replaced]
    positives = [clause for clause in effective if clause.affirmative]
    if not positives:
        return Proof(Status.INSUFFICIENT, Reason.MISSING, None)

    values = {clause.value for clause in positives}
    negatives = [clause for clause in effective if not clause.affirmative and clause.value in values]
    required = {clause.key: clause for clause in [*positives, *negatives]}
    for clause in positives:
        while clause.replaces is not None:
            clause = by_key[clause.replaces]
            required[clause.key] = clause
    ordered = tuple(sorted(required.values(), key=lambda clause: clause.passage.citation.span_id))
    if len(values) > 1 or negatives:
        return Proof(Status.CONFLICTING, Reason.CONFLICT, None, ordered)
    reason = Reason.SUPERSEDED if any(clause.replaces for clause in positives) else Reason.APPLICABLE
    return Proof(Status.SUPPORTED, reason, positives[0].value, ordered)


class Verifier:
    def __init__(self, index: Index) -> None:
        self.index = index
        self.clauses = {}
        for bundle_id, bundle in index.bundles.items():
            clauses = tuple(
                clause for passage in bundle.passages if (clause := parse_clause(passage)) is not None
            )
            if len({clause.key for clause in clauses}) != len(clauses):
                raise ValueError("Duplicate operative clause identifier")
            self.clauses[bundle_id] = clauses

    def proof(self, target: Target) -> Proof:
        bundle = self.index.bundles[target.bundle_id]
        return resolve(self.clauses[target.bundle_id], bundle.spec.entity, target)

    def verify(
        self,
        target: Target,
        proposal: FieldResult,
        candidates: tuple[Passage, ...],
        proof: Proof,
    ) -> bool:
        if (proposal.field, proposal.status, proposal.reason, proposal.value) != (
            target.field,
            proof.status,
            proof.reason,
            proof.value,
        ):
            return False
        retrieved = {passage.citation.span_id for passage in candidates}
        required = {clause.passage.citation.span_id for clause in proof.clauses}
        actual = {citation.span_id for citation in proposal.citations}
        return (
            actual == required
            and actual <= retrieved
            and all(
                self.index.verify_citation(target.bundle_id, citation) for citation in proposal.citations
            )
        )
