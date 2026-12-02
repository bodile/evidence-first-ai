import pytest

from evidence_first.extract import Reviewer
from evidence_first.retrieve import retrieve
from evidence_first.schemas import FieldResult, Money, Reason, Status, Target


def target(bundle, field="notice_period", scope="primary", day="2030-07-01"):
    return Target(bundle_id=bundle, field=field, scope=scope, as_of=day)


def clause(index, bundle, key):
    return next(
        item for item in index.bundles[bundle].passages if item.citation.quote.startswith(f"{key}. ")
    )


class StaticGenerator:
    def __init__(self, value):
        self.value = value

    def propose(self, _target, _entity, _passages):
        return self.value


@pytest.mark.parametrize(
    ("query", "clause_key", "proposed"),
    [
        (target("amber"), "T01", 12),  # correct phrase, wrong scope
        (target("birch", day="2030-02-20"), "A01", 14),  # amendment not effective yet
        (target("amber"), "X02", 30),  # fee clause offered for a notice period
        (target("birch", "monthly_fee"), "X01", Money(currency="USD", minor_units=7500)),  # wrong entity
        (target("amber"), "N01", 31),  # correct evidence, wrong normalized value
        (target("cinder"), "N03", 20),  # negative text and a disagreement left out
        (target("dune", scope="pilot", day="2030-02-10"), "A04", 88),  # wrong scope in named override
        (target("birch", "monthly_fee"), "J01", Money(currency="USD", minor_units=99900)),  # outside terms
    ],
)
def test_exact_quotes_are_not_sufficient(index, query, clause_key, proposed):
    passage = clause(index, query.bundle_id, clause_key)
    assert index.verify_citation(query.bundle_id, passage.citation)
    proposal = FieldResult(
        field=query.field,
        status=Status.SUPPORTED,
        reason=Reason.APPLICABLE,
        value=proposed,
        citations=(passage.citation,),
    )
    reviewer = Reviewer(index, StaticGenerator(proposal))
    candidates = tuple(dict.fromkeys((passage, *retrieve(index, query))))
    assert not reviewer.verifier.verify(query, proposal, candidates, reviewer.verifier.proof(query))
    result = reviewer.review(query, "generator", candidates=candidates)
    assert result.status == Status.INSUFFICIENT
    assert result.reason == Reason.REJECTED
    assert result.citations == ()


def test_invalid_spans_and_cross_bundle(index):
    citation = clause(index, "amber", "N01").citation
    assert not index.verify_citation("birch", citation)
    for change in (
        {"quote": citation.quote + "!"},
        {"start": citation.end},
        {"end": citation.end + 13000},
        {"page_number": 2},
        {"span_id": "forged"},
        {"page_id": "forged"},
        {"document_id": "forged"},
    ):
        assert not index.verify_citation("amber", citation.model_copy(update=change))


def test_effective_amendment_citation_and_both_conflict_sides(index):
    reviewer = Reviewer(index)
    early = reviewer.review(target("birch", day="2030-05-31"))
    late = reviewer.review(target("birch", day="2030-06-01"))
    assert early.value == 21 and early.reason == Reason.APPLICABLE
    assert late.value == 14 and late.reason == Reason.SUPERSEDED
    assert {citation.span_id for citation in late.citations} == {
        clause(index, "birch", key).citation.span_id for key in ("N01", "A01")
    }
    conflict = reviewer.review(target("cinder"))
    assert conflict.status == Status.CONFLICTING and conflict.value is None
    assert {citation.span_id for citation in conflict.citations} == {
        clause(index, "cinder", key).citation.span_id for key in ("N01", "A03")
    }
    contradictory = reviewer.review(target("flint", "monthly_fee"))
    assert contradictory.status == Status.CONFLICTING
    assert any(" is not " in citation.quote for citation in contradictory.citations)


def test_absent_invalid_and_unretrieved_evidence_abstain(index):
    reviewer = Reviewer(index)
    result = reviewer.review(target("amber", "monthly_fee"))
    assert result.reason == Reason.MISSING and result.citations == ()
    assert reviewer.review(target("dune", scope="pilot", day="2030-04-01")).reason == Reason.MISSING
    assert reviewer.review(target("dune", scope="pilot")).reason == Reason.MISSING
    incomplete = reviewer.review(target("birch"), candidates=(clause(index, "birch", "A01"),))
    assert incomplete.reason == Reason.INCOMPLETE and incomplete.citations == ()
    one_side = reviewer.review(target("cinder"), candidates=(clause(index, "cinder", "N01"),))
    assert one_side.reason == Reason.INCOMPLETE and one_side.citations == ()
