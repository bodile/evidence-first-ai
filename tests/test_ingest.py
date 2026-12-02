import hashlib
import sqlite3

import pytest

from evidence_first.config import ROOT, SETTINGS
from evidence_first.ingest import allowed_path, extract_pages, normalize, read_limited
from evidence_first.retrieve import retrieve
from evidence_first.schemas import Target


def test_pdf_and_markdown_page_offsets_and_versions(index):
    seen_formats = set()
    for bundle_id, bundle in index.bundles.items():
        for doc in bundle.documents:
            raw = (ROOT / "fixtures" / doc.spec.path).read_bytes()
            assert doc.id.endswith(hashlib.sha256(raw).hexdigest()[:16])
            assert len(doc.pages) == doc.spec.page_count
            if doc.spec.format == "pdf":
                assert doc.spec.source
                source = (ROOT / "fixtures" / doc.spec.source).read_bytes()
                assert tuple(page.text for page in doc.pages) == extract_pages(source, "md")
        for passage in bundle.passages:
            citation, doc, page = index.evidence(bundle_id, passage.citation.span_id)
            seen_formats.add(doc.spec.format)
            assert index.verify_citation(bundle_id, citation)
            assert page.text[citation.start : citation.end] == citation.quote
    assert seen_formats == {"pdf", "md"}


def test_normalization_and_file_limits(tmp_path):
    assert normalize("\r\nCafe\N{COMBINING ACUTE ACCENT}  \r\n  Contract\t\r\n") == "Café\n  Contract"
    with pytest.raises(ValueError, match="Malformed PDF"):
        extract_pages(b"not PDF", "pdf")
    with pytest.raises(ValueError, match="Malformed Markdown"):
        extract_pages(b"%PDF-1.7", "md")
    with pytest.raises(ValueError, match="page limit"):
        extract_pages(b"\n<!-- pagebreak -->\n".join([b"page"] * 11), "md")
    with pytest.raises(ValueError, match="text limit"):
        extract_pages(b"T" * (SETTINGS.max_page_chars + 1), "md")
    large = tmp_path / "oversize"
    large.write_bytes(b"X" * (SETTINGS.max_file_bytes + 1))
    with pytest.raises(ValueError, match="byte limit"):
        read_limited(large)


def test_allowlist_blocks_traversal_and_external_symlinks(tmp_path):
    root = tmp_path / "root"
    (root / "originals").mkdir(parents=True)
    file = tmp_path / "external.md"
    file.write_text("external")
    (root / "originals" / "link.md").symlink_to(file)
    for path in ("originals/../external.md", str(file), "originals/link.md", "pdfs/link.md"):
        with pytest.raises(ValueError, match="allowlist"):
            allowed_path(root, path, "originals", ".md")


def test_retrieval_scope_order_and_sqlite_snapshot(index, tmp_path):
    target = Target(bundle_id="birch", scope="primary", as_of="2030-07-01", field="notice_period")
    results = retrieve(index, target)
    assert results == retrieve(index, target)
    assert 0 < len(results) <= SETTINGS.retrieval_k
    assert all(p.bundle_id == "birch" for p in results)
    destination = tmp_path / "index.sqlite"
    index.persist(destination)
    with sqlite3.connect(destination) as db:
        assert db.execute("SELECT COUNT(*) FROM pages").fetchone() == (60,)
        assert db.execute("SELECT value FROM metadata WHERE name='index_version'").fetchone() == (
            index.version,
        )
        quote = results[0].citation
        text = db.execute("SELECT text FROM pages WHERE id=?", (quote.page_id,)).fetchone()[0]
        assert text[quote.start : quote.end] == quote.quote
