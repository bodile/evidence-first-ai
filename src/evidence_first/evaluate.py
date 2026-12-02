import json
from collections import Counter
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter
from typing import Literal

from .extract import Reviewer
from .index import Index
from .ingest import Corpus, digest, read_limited
from .retrieve import retrieve
from .schemas import Citation, FieldValue, Status, Target


class GoldTask(Target):
    id: str
    split: Literal["dev", "eval"]
    status: Status
    value: FieldValue | None
    required: tuple[Citation, ...]


def load_gold(root: Path, corpus: Corpus) -> tuple[dict, tuple[GoldTask, ...]]:
    raw = read_limited(root / "gold.jsonl")
    freeze = json.loads(read_limited(root / "freeze.json"))
    if digest(raw) != freeze["gold.jsonl"] or corpus.manifest_hash != freeze["manifest.json"]:
        raise ValueError("Gold tasks do not match the frozen fingerprint")
    tasks = tuple(GoldTask.model_validate_json(line) for line in raw.splitlines())
    specs = {bundle.spec.id: bundle.spec for bundle in corpus.bundles}
    counts = Counter(task.bundle_id for task in tasks)
    family_splits = {(spec.template_family, spec.split) for spec in specs.values()}
    split_sizes = Counter(spec.split for spec in specs.values())
    if (
        len(tasks) != freeze["tasks"]
        or len({task.id for task in tasks}) != len(tasks)
        or counts != {bundle_id: 4 for bundle_id in specs}
        or split_sizes != {"dev": freeze["development_bundles"], "eval": freeze["evaluation_bundles"]}
        or len(family_splits) != len({family for family, _ in family_splits})
        or any(task.split != specs[task.bundle_id].split for task in tasks)
    ):
        raise ValueError("Frozen task inventory or split is inconsistent")
    return freeze, tasks


def ratio(numerator: int, denominator: int) -> dict:
    return {
        "count": numerator,
        "total": denominator,
        "rate": numerator / denominator if denominator else None,
    }


def task_result(index: Index, reviewer: Reviewer, task: GoldTask) -> dict:
    target = Target(bundle_id=task.bundle_id, scope=task.scope, as_of=task.as_of, field=task.field)
    if not all(index.verify_citation(task.bundle_id, citation) for citation in task.required):
        raise ValueError(f"Unresolvable gold citation for task {task.id}")
    t0 = perf_counter()
    candidates = retrieve(index, target)
    retrieval_ms = (perf_counter() - t0) * 1000
    result = reviewer.review(target, candidates=candidates)
    total_ms = (perf_counter() - t0) * 1000
    ranked_ids = [passage.citation.span_id for passage in candidates]
    required_ids = {item.span_id for item in task.required}
    citations_correct = required_ids == {citation.span_id for citation in result.citations}
    valid_citations = sum(index.verify_citation(task.bundle_id, citation) for citation in result.citations)
    field_correct = task.status == result.status and task.value == result.value
    return {
        "id": task.id,
        "split": task.split,
        "target": target.model_dump(mode="json"),
        "expected": task.model_dump(mode="json", include={"status", "value", "required"}),
        "actual": result.model_dump(mode="json"),
        "ranked_span_ids": ranked_ids,
        "has_required_evidence": bool(required_ids),
        "all_required_retrieved": bool(required_ids) and required_ids.issubset(ranked_ids),
        "citations_correct": citations_correct,
        "valid_citations": valid_citations,
        "field_correct": field_correct,
        "fully_correct": field_correct and citations_correct and valid_citations == len(result.citations),
        "latency_ms": {"retrieval": retrieval_ms, "total": total_ms},
    }


def summarize(rows: list[dict]) -> dict:
    evidence_tasks = [row for row in rows if row["has_required_evidence"]]
    cited = [row for row in rows if row["actual"]["citations"]]
    supported = [row for row in rows if row["actual"]["status"] == Status.SUPPORTED]
    statuses = tuple(Status)
    confusion = {gold: dict.fromkeys(statuses, 0) for gold in statuses}
    for row in rows:
        confusion[row["expected"]["status"]][row["actual"]["status"]] += 1
    latency = {}
    for stage in ("retrieval", "total"):
        samples = [row["latency_ms"][stage] for row in rows]
        latency[stage] = {
            "milliseconds": {
                "p50": median(samples),
                "p95": quantiles(samples, n=100, method="inclusive")[94],
            },
            "tasks": len(samples),
        }
    return {
        "tasks": len(rows),
        "recall_at_5_all_required": ratio(
            sum(row["all_required_retrieved"] for row in evidence_tasks), len(evidence_tasks)
        ),
        "exact_citation_validity": ratio(
            sum(row["valid_citations"] for row in cited),
            sum(len(row["actual"]["citations"]) for row in cited),
        ),
        "tasks_with_all_emitted_citations_valid": ratio(
            sum(row["valid_citations"] == len(row["actual"]["citations"]) for row in cited), len(cited)
        ),
        "field_accuracy": ratio(sum(row["field_correct"] for row in rows), len(rows)),
        "complete_result_accuracy": ratio(sum(row["fully_correct"] for row in rows), len(rows)),
        "supported_coverage": ratio(len(supported), len(rows)),
        "incorrect_supported": ratio(sum(not row["fully_correct"] for row in supported), len(supported)),
        "status_confusion": confusion,
        "latency": latency,
    }
