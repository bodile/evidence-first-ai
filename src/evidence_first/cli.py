import argparse
import json
import os
import platform
import random
import sqlite3
import tempfile
from dataclasses import asdict
from importlib.metadata import version
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from .config import ROOT, SETTINGS
from .evaluate import load_gold, summarize, task_result
from .extract import Reviewer
from .index import Index
from .ingest import digest, load_corpus

EXAMPLES = ("amber-notice", "amber-fee", "cinder-notice", "birch-notice")
SMOKE_BUDGET_SECONDS = 120


def write_json(path: Path, data: object) -> None:
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, encoding="utf-8", delete=False) as file:
        staging = Path(file.name)
        try:
            file.write(json.dumps(data, indent=2, sort_keys=True) + "\n")
            file.close()
            staging.replace(path)
        finally:
            staging.unlink(missing_ok=True)


def publish_data(index: Index, output: Path, tasks: list[dict]) -> dict[str, str]:
    filenames = {
        "index": "index.sqlite",
        "task_results": "task-results.json",
        "demo_cases": "demo-cases.json",
    }
    destination = output / "runs" / uuid4().hex
    destination.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output, prefix=".staging-") as directory:
        staging = Path(directory) / "data"
        staging.mkdir()
        index.persist(staging / filenames["index"])
        write_json(staging / filenames["task_results"], tasks)
        write_json(staging / filenames["demo_cases"], [row for row in tasks if row["id"] in EXAMPLES])
        staging.replace(destination)
    return {
        key: (destination / filename).relative_to(output).as_posix() for key, filename in filenames.items()
    }


def checks_for(tables: dict, rows: list[dict], elapsed: float, split: str) -> dict[str, bool]:
    selected = {row["id"]: row for row in rows}
    return {
        "demo_cases": all(selected[name]["fully_correct"] for name in EXAMPLES),
        "citation_validity": tables["all"]["exact_citation_validity"]["rate"] == 1,
        "no_incorrect_supported": tables["all"]["incorrect_supported"]["rate"] == 0,
        "all_tasks_ran": len(rows) == (48 if split == "all" else 24),
        "within_smoke_budget": elapsed <= SMOKE_BUDGET_SECONDS,
    }


def run(output: Path, split: str) -> int:
    start = perf_counter()
    random.seed(SETTINGS.seed)
    fixture_root = ROOT / "fixtures"
    output.mkdir(parents=True, exist_ok=True)
    corpus = load_corpus(fixture_root)
    freeze, gold = load_gold(fixture_root, corpus)
    if freeze["seed"] != SETTINGS.seed:
        raise ValueError("Run seed differs from the frozen seed")
    configuration = {
        **asdict(SETTINGS),
        "python_hash_seed": os.getenv("PYTHONHASHSEED"),
        "adapter": "offline",
        "split": split,
        "smoke_budget_seconds": SMOKE_BUDGET_SECONDS,
    }
    fingerprints = {
        "manifest_sha256": corpus.manifest_hash,
        "gold_sha256": freeze["gold.jsonl"],
        "freeze_sha256": digest((fixture_root / "freeze.json").read_bytes()),
        "uv_lock_sha256": digest((ROOT / "uv.lock").read_bytes()),
        "config_sha256": digest(json.dumps(configuration, sort_keys=True).encode()),
    }
    index = Index(corpus)
    try:
        reviewer = Reviewer(index)
        tasks = [
            task_result(index, reviewer, task) for task in gold if split == "all" or task.split == split
        ]
        tables = {"all": summarize(tasks)}
        for name in ("dev", "eval"):
            group = [task for task in tasks if task["split"] == name]
            if group:
                tables[name] = summarize(group)
        reproducibility = {
            "semantic_results_sha256": digest(
                json.dumps(
                    [{key: value for key, value in row.items() if key != "latency_ms"} for row in tasks],
                    sort_keys=True,
                ).encode()
            )
        }
        artifact_paths = publish_data(index, output, tasks)
        total = perf_counter() - start
        # The development command can run before the locked evaluation is opened.
        checks = (
            checks_for(tables, tasks, total, split)
            if split != "eval"
            else {"all_tasks_ran": len(tasks) == 24, "within_smoke_budget": total <= SMOKE_BUDGET_SECONDS}
        )
        summary = {
            "completion_status": "passed" if all(checks.values()) else "failed",
            "checks": checks,
            "index_version": index.version,
            "configuration": configuration,
            "fingerprints": fingerprints,
            "reproducibility": reproducibility,
            "runtime": {
                "python": platform.python_version(),
                "sqlite": sqlite3.sqlite_version,
                "platform": platform.system(),
                "machine": platform.machine(),
                "pydantic": version("pydantic"),
                "pypdf": version("pypdf"),
                "elapsed_seconds": total,
            },
            "metrics": tables,
            "artifacts": artifact_paths,
        }
        summary_path = output / "run-summary.json"
        write_json(summary_path, summary)
    finally:
        index.close()
    print(summary_path.resolve())
    if not all(checks.values()):
        print("Failed checks", ", ".join(key for key, passed in checks.items() if not passed))
    return 0 if all(checks.values()) else 1


def compare(first: Path, second: Path) -> int:
    runs = [json.loads(path.read_text(encoding="utf-8")) for path in (first, second)]
    same = all(runs[0][key] == runs[1][key] for key in ("fingerprints", "reproducibility", "index_version"))
    passed = all(run["completion_status"] == "passed" for run in runs)
    print("Seeded outputs match." if same and passed else "Seeded comparison failed.")
    return 0 if same and passed else 1


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Review and evaluate the frozen fictional agreement corpus."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    demo = commands.add_parser("demo")
    demo.add_argument("--output", type=Path, default=ROOT / "artifacts")
    demo.add_argument("--split", choices=("all", "dev", "eval"), default="all")
    comparison = commands.add_parser("compare")
    comparison.add_argument("first", type=Path)
    comparison.add_argument("second", type=Path)
    args = parser.parse_args()
    code = run(args.output, args.split) if args.command == "demo" else compare(args.first, args.second)
    raise SystemExit(code)
