from .index import Index
from .ingest import Passage
from .schemas import FieldName, Target

ALIASES = {
    FieldName.NOTICE: ("notice period", "cancellation notice"),
    FieldName.FEE: ("monthly fee", "recurring charge"),
    FieldName.RENEWAL: ("renewal date", "renews on", "renew on"),
}
QUESTIONS = {
    FieldName.NOTICE: ("notice period", "what is the notice period", "how much notice is required"),
    FieldName.FEE: ("monthly fee", "what is the monthly fee", "what is the recurring charge"),
    FieldName.RENEWAL: ("renewal date", "what is the renewal date", "when does the service renew"),
}


def question_field(question: str) -> FieldName | None:
    normalized = " ".join(question.casefold().strip().removesuffix("?").split())
    return next((field for field, texts in QUESTIONS.items() if normalized in texts), None)


def retrieve(index: Index, target: Target) -> tuple[Passage, ...]:
    # Only controlled aliases and enumerated scope are composed into FTS input.
    phrases = " OR ".join(f'"{alias}"' for alias in ALIASES[target.field])
    return index.search(target.bundle_id, f'({phrases}) AND "{target.scope.value}"')
