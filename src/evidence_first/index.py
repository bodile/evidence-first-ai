import json
import os
import sqlite3
import tempfile
from dataclasses import asdict
from pathlib import Path
from threading import Lock
from types import MappingProxyType

from .config import SETTINGS
from .ingest import Corpus, Document, Page, Passage, digest
from .schemas import Citation


class Index:
    """Read-only after construction. Each bundle has its own FTS ranking corpus."""

    def __init__(self, corpus: Corpus) -> None:
        self.version = digest(json.dumps([corpus.manifest_hash, asdict(SETTINGS)], sort_keys=True).encode())
        self.bundles = MappingProxyType({bundle.spec.id: bundle for bundle in corpus.bundles})
        self._tables = {bundle_id: f"fts_{n}" for n, bundle_id in enumerate(self.bundles)}
        self._docs = {
            (bundle.spec.id, doc.id): doc for bundle in corpus.bundles for doc in bundle.documents
        }
        self._pages = {
            (bundle_id, page.id): (doc, page)
            for (bundle_id, _), doc in self._docs.items()
            for page in doc.pages
        }
        self._passages = {
            (bundle.spec.id, passage.citation.span_id): passage
            for bundle in corpus.bundles
            for passage in bundle.passages
        }
        self._lock = Lock()
        self._db = sqlite3.connect(":memory:", check_same_thread=False)
        try:
            self._create_tables()
        except BaseException:
            self._db.close()
            raise

    def _create_tables(self) -> None:
        with self._db:
            self._db.executescript("""
                CREATE TABLE metadata (name TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE documents (
                    id TEXT PRIMARY KEY, bundle_id TEXT NOT NULL, document_key TEXT NOT NULL,
                    format TEXT NOT NULL, sha256 TEXT NOT NULL
                );
                CREATE TABLE pages (
                    id TEXT PRIMARY KEY, document_id TEXT NOT NULL REFERENCES documents(id),
                    page_number INTEGER NOT NULL, text TEXT NOT NULL
                );
                CREATE TABLE passages (
                    id TEXT PRIMARY KEY, page_id TEXT NOT NULL REFERENCES pages(id),
                    start INTEGER NOT NULL, end INTEGER NOT NULL, operative INTEGER NOT NULL
                );
                """)
            self._db.execute("INSERT INTO metadata VALUES ('index_version', ?)", (self.version,))
            for bundle_id, bundle in self.bundles.items():
                table = self._tables[bundle_id]
                self._db.execute(
                    f"CREATE VIRTUAL TABLE {table} "
                    "USING fts5(span_id UNINDEXED, body, tokenize='unicode61')"
                )
                for doc in bundle.documents:
                    self._db.execute(
                        "INSERT INTO documents VALUES (?, ?, ?, ?, ?)",
                        (doc.id, bundle_id, doc.spec.key, doc.spec.format, doc.spec.sha256),
                    )
                    self._db.executemany(
                        "INSERT INTO pages VALUES (?, ?, ?, ?)",
                        ((page.id, doc.id, page.number, page.text) for page in doc.pages),
                    )
                self._db.executemany(
                    "INSERT INTO passages VALUES (?, ?, ?, ?, ?)",
                    (
                        (
                            p.citation.span_id,
                            p.citation.page_id,
                            p.citation.start,
                            p.citation.end,
                            p.operative,
                        )
                        for p in bundle.passages
                    ),
                )
                self._db.executemany(
                    f"INSERT INTO {table}(span_id, body) VALUES (?, ?)",
                    ((p.citation.span_id, p.citation.quote) for p in bundle.passages),
                )
        self._db.execute("PRAGMA query_only=ON")

    def search(self, bundle_id: str, match: str) -> tuple[Passage, ...]:
        table = self._tables[bundle_id]
        with self._lock:
            rows = self._db.execute(
                f"SELECT span_id FROM {table} WHERE {table} MATCH ? "
                "ORDER BY bm25(" + table + "), span_id LIMIT ?",
                (match, SETTINGS.retrieval_k),
            ).fetchall()
        return tuple(self._passages[(bundle_id, span_id)] for (span_id,) in rows)

    def passage(self, bundle_id: str, span_id: str) -> Passage:
        return self._passages[(bundle_id, span_id)]

    def verify_citation(self, bundle_id: str, citation: Citation) -> bool:
        stored = self._passages.get((bundle_id, citation.span_id))
        source = self._pages.get((bundle_id, citation.page_id))
        if stored is None or source is None or stored.citation != citation:
            return False
        doc, page = source
        return (
            citation.document_id == doc.id
            and citation.page_number == page.number
            and 0 <= citation.start < citation.end <= len(page.text)
            and citation.quote == page.text[citation.start : citation.end]
        )

    def evidence(self, bundle_id: str, span_id: str) -> tuple[Citation, Document, Page]:
        citation = self.passage(bundle_id, span_id).citation
        doc, page = self._pages[(bundle_id, citation.page_id)]
        return citation, doc, page

    def persist(self, path: Path) -> None:
        """Atomically publish a complete snapshot for offline inspection."""
        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, name = tempfile.mkstemp(dir=path.parent, suffix=".sqlite")
        os.close(descriptor)
        staging = Path(name)
        try:
            target = sqlite3.connect(staging)
            try:
                with self._lock:
                    self._db.backup(target)
            finally:
                target.close()
            staging.replace(path)
        finally:
            staging.unlink(missing_ok=True)

    def close(self) -> None:
        with self._lock:
            self._db.close()
