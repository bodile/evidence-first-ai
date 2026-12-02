from typing import Protocol

from .config import SETTINGS
from .index import Index
from .ingest import Passage
from .retrieve import retrieve
from .schemas import FieldResult, Mode, Reason, Status, Target
from .verify import Verifier, parse_clause, resolve


class GeneratorUnavailable(Exception):
    """The configured service could not return a response."""


class Generator(Protocol):
    def propose(self, target: Target, entity: str, passages: tuple[Passage, ...]) -> FieldResult | None: ...


def abstain(target: Target, reason: Reason) -> FieldResult:
    return FieldResult(
        field=target.field,
        status=Status.INSUFFICIENT,
        reason=reason,
        value=None,
        citations=(),
    )


def offline(target: Target, entity: str, candidates: tuple[Passage, ...]) -> FieldResult:
    clauses = tuple(clause for passage in candidates if (clause := parse_clause(passage)) is not None)
    proof = resolve(clauses, entity, target)
    return FieldResult(
        field=target.field,
        status=proof.status,
        reason=proof.reason,
        value=proof.value,
        citations=tuple(clause.passage.citation for clause in proof.clauses),
    )


class Reviewer:
    def __init__(self, index: Index, generator: Generator | None = None) -> None:
        self.index = index
        self.verifier = Verifier(index)
        self.generator = generator

    def check_context(self, target: Target) -> None:
        if target.scope not in self.index.bundles[target.bundle_id].spec.scopes:
            raise ValueError("Unknown scope for bundle")

    def review(
        self,
        target: Target,
        mode: Mode = "offline",
        *,
        candidates: tuple[Passage, ...] | None = None,
    ) -> FieldResult:
        self.check_context(target)
        if candidates is None:
            candidates = retrieve(self.index, target)
        proof = self.verifier.proof(target)
        fetched = {passage.citation.span_id for passage in candidates}
        if any(clause.passage.citation.span_id not in fetched for clause in proof.clauses):
            return abstain(target, Reason.INCOMPLETE)
        if proof.status is Status.INSUFFICIENT:
            return abstain(target, proof.reason)

        entity = self.index.bundles[target.bundle_id].spec.entity
        if mode == "generator":
            if self.generator is None:
                return abstain(target, Reason.UNAVAILABLE)
            if len(candidates) > SETTINGS.retrieval_k or any(
                passage.bundle_id != target.bundle_id
                or not self.index.verify_citation(target.bundle_id, passage.citation)
                or self.index.passage(target.bundle_id, passage.citation.span_id) != passage
                for passage in candidates
            ):
                return abstain(target, Reason.REJECTED)
            try:
                proposal = self.generator.propose(target, entity, candidates)
            except GeneratorUnavailable:
                return abstain(target, Reason.UNAVAILABLE)
        else:
            proposal = offline(target, entity, candidates)
        if proposal is None or not self.verifier.verify(target, proposal, candidates, proof):
            return abstain(target, Reason.REJECTED)
        return proposal
