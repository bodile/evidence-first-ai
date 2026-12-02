import hashlib
import io
import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Annotated, Literal

from pydantic import Field
from pypdf import PdfReader

from .config import ROOT, SETTINGS
from .schemas import BundleItem, Citation, Contract

SHA256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
DocKey = Literal["agreement", "schedule", "amendment"]
FileFormat = Literal["md", "pdf"]
PAGE_BREAK = "\n<!-- pagebreak -->\n"
TERMS_START = "AGREEMENT TERMS"
TERMS_END = "END TERMS"


class DocumentSpec(Contract):
    key: DocKey
    format: FileFormat
    path: str
    sha256: SHA256
    kind: DocKey
    page_count: Annotated[int, Field(ge=1, le=10)]
    source: str | None = None
    source_sha256: SHA256 | None = None


class BundleSpec(BundleItem):
    template_family: str
    split: Literal["dev", "eval"]
    documents: tuple[DocumentSpec, ...]


class Manifest(Contract):
    schema_version: Literal[1] = Field(alias="schema")
    origin: str
    rights: str
    source_rights: str
    bundles: tuple[BundleSpec, ...]


@dataclass(frozen=True)
class Page:
    id: str
    number: int
    text: str


@dataclass(frozen=True)
class Document:
    id: str
    spec: DocumentSpec
    pages: tuple[Page, ...]


@dataclass(frozen=True)
class Passage:
    bundle_id: str
    document_key: DocKey
    citation: Citation
    operative: bool


@dataclass(frozen=True)
class Bundle:
    spec: BundleSpec
    documents: tuple[Document, ...]
    passages: tuple[Passage, ...]


@dataclass(frozen=True)
class Corpus:
    manifest_hash: str
    bundles: tuple[Bundle, ...]


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def allowed_path(root: Path, relative: str, folder: str, suffix: str) -> Path:
    path = PurePosixPath(relative)
    if (
        len(path.parts) != 2
        or path.parts[0] != folder
        or path.suffix != suffix
        or re.fullmatch(r"[a-z0-9-]+", path.stem) is None
        or path.as_posix() != relative
    ):
        raise ValueError("Path outside the fixture allowlist")
    resolved = root.joinpath(*path.parts).resolve(strict=True)
    if not resolved.is_relative_to(root) or not resolved.is_file():
        raise ValueError("Path outside the fixture allowlist")
    return resolved


def read_limited(path: Path) -> bytes:
    with path.open("rb") as file:
        raw = file.read(SETTINGS.max_file_bytes + 1)
    if len(raw) > SETTINGS.max_file_bytes:
        raise ValueError("Fixture file exceeds byte limit")
    return raw


def normalize(text: str) -> str:
    """NFC Unicode, LF, trailing whitespace removed per line, outer blank lines removed."""
    lines = unicodedata.normalize("NFC", text).replace("\r\n", "\n").replace("\r", "\n")
    return "\n".join(line.rstrip() for line in lines.split("\n")).strip("\n")


def extract_pages(raw: bytes, fmt: FileFormat) -> tuple[str, ...]:
    if fmt == "md":
        decoded = raw.decode("utf-8")
        if "\x00" in decoded or decoded.startswith("%PDF-"):
            raise ValueError("Malformed Markdown fixture")
        pieces = re.split(r"\r?\n<!-- pagebreak -->\r?\n", decoded)
    elif fmt == "pdf":
        if not raw.startswith(b"%PDF-"):
            raise ValueError("Malformed PDF fixture")
        reader = PdfReader(io.BytesIO(raw), strict=True)
        if reader.is_encrypted or not 1 <= len(reader.pages) <= SETTINGS.max_pages_per_document:
            raise ValueError("PDF is encrypted or outside the page limit")
        pieces = [page.extract_text() for page in reader.pages]
    else:
        raise ValueError("Unsupported fixture format")

    normalized = tuple(map(normalize, pieces))
    if not 1 <= len(normalized) <= SETTINGS.max_pages_per_document:
        raise ValueError("Fixture outside the page limit")
    if any(not page.strip() or len(page) > SETTINGS.max_page_chars for page in normalized):
        raise ValueError("Page has no text layer or exceeds text limit")
    return normalized


def load_document(root: Path, bundle_id: str, spec: DocumentSpec) -> Document:
    folder = "pdfs" if spec.format == "pdf" else "originals"
    raw = read_limited(allowed_path(root, spec.path, folder, "." + spec.format))
    if digest(raw) != spec.sha256 or spec.key != spec.kind:
        raise ValueError("Document does not match the manifest")
    if spec.format == "pdf":
        if spec.source is None or spec.source_sha256 is None:
            raise ValueError("PDF fixture requires source provenance")
        original = read_limited(allowed_path(root, spec.source, "originals", ".txt"))
        if digest(original) != spec.source_sha256:
            raise ValueError("PDF source does not match the manifest")
    doc_id = f"{bundle_id}.{spec.key}.{spec.sha256[:16]}"
    texts = extract_pages(raw, spec.format)
    if len(texts) != spec.page_count:
        raise ValueError("Page count does not match the manifest")
    pages = tuple(Page(f"{doc_id}.p{n}", n, text) for n, text in enumerate(texts, 1))
    return Document(doc_id, spec, pages)


def page_passages(bundle_id: str, document: Document, page: Page) -> list[Passage]:
    in_terms = False
    passages = []
    offset = 0
    for line in page.text.split("\n"):
        start, end = offset, offset + len(line)
        offset = end + 1
        if line == TERMS_START:
            if in_terms:
                raise ValueError("Nested terms block")
            in_terms = True
        elif line == TERMS_END:
            if not in_terms:
                raise ValueError("Unmatched terms boundary")
            in_terms = False
        elif line.strip():
            citation = Citation(
                document_id=document.id,
                page_id=page.id,
                span_id=f"{page.id}.{start}-{end}",
                page_number=page.number,
                start=start,
                end=end,
                quote=line,
            )
            passages.append(Passage(bundle_id, document.spec.key, citation, in_terms))
    if in_terms:
        raise ValueError("Unclosed terms block")
    return passages


def load_corpus(root: Path = ROOT / "fixtures") -> Corpus:
    root = root.resolve(strict=True)
    raw = read_limited(root / "manifest.json")
    freeze = json.loads(read_limited(root / "freeze.json"))
    manifest_hash = digest(raw)
    if manifest_hash != freeze["manifest.json"]:
        raise ValueError("Manifest does not match the frozen fingerprint")
    specs = Manifest.model_validate_json(raw).bundles
    if len(specs) != 12 or len({spec.id for spec in specs}) != len(specs):
        raise ValueError("Invalid bundle inventory")
    bundles = []
    for spec in specs:
        if len(spec.documents) != 3 or len({doc.key for doc in spec.documents}) != 3:
            raise ValueError("Bundle requires distinct agreement, schedule and amendment documents")
        documents = tuple(load_document(root, spec.id, doc) for doc in spec.documents)
        passages = tuple(
            passage
            for doc in documents
            for page in doc.pages
            for passage in page_passages(spec.id, doc, page)
        )
        if len(passages) > SETTINGS.max_passages_per_bundle:
            raise ValueError("Bundle exceeds the passage limit")
        bundles.append(Bundle(spec, documents, passages))
    return Corpus(manifest_hash, tuple(sorted(bundles, key=lambda bundle: bundle.spec.id)))
