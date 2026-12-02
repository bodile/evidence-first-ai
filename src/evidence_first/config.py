from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    seed: int = 317
    max_request_bytes: int = 4096
    max_file_bytes: int = 262_144
    max_pages_per_document: int = 10
    max_page_chars: int = 12_000
    max_passages_per_bundle: int = 400
    retrieval_k: int = 5
    normalization_version: str = "nfc-lf-rstrip-v1"
    retrieval_version: str = "bundle-fts5-bm25-v1"
    verifier_version: str = "typed-operative-clauses-v1"


SETTINGS = Settings()
