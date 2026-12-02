"""Rebuild deterministic PDFs and verify the frozen corpus without rewriting gold labels."""

import argparse
import hashlib
import json
from pathlib import Path

from pypdf import PdfReader
from reportlab.lib.pagesizes import letter
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

ROOT = Path(__file__).resolve().parents[1] / "fixtures"
PAGE_BREAK = "\n<!-- pagebreak -->\n"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def render_pdf(source: Path, destination: Path) -> None:
    canvas = Canvas(str(destination), pagesize=letter, invariant=True, pageCompression=True)
    canvas.setCreator("evidence-first-ai")
    canvas.setAuthor("Fictional demo corpus")
    canvas.setTitle(source.stem.replace("-", " "))
    for page in source.read_text(encoding="utf-8").strip().split(PAGE_BREAK):
        lines = page.splitlines()
        if len(lines) > 40:
            raise ValueError(f"Too many lines in {source.name}")
        y = 728
        for line_number, line in enumerate(lines):
            font, size = ("Helvetica-Bold", 17) if line_number == 0 else ("Helvetica", 9)
            if not line.isascii() or stringWidth(line, font, size) > 504:
                raise ValueError(f"Line cannot fit the fixture page in {source.name}")
            canvas.setFont(font, size)
            canvas.drawString(54, y, line)
            y -= 28 if line_number == 0 else 15
        canvas.showPage()
    canvas.save()


def verify_frozen() -> None:
    freeze = json.loads((ROOT / "freeze.json").read_text())
    for name in ("manifest.json", "gold.jsonl"):
        if digest(ROOT / name) != freeze[name]:
            raise SystemExit(f"Frozen benchmark digest mismatch: {name}")
    manifest = json.loads((ROOT / "manifest.json").read_text())
    for bundle in manifest["bundles"]:
        for doc in bundle["documents"]:
            if digest(ROOT / doc["path"]) != doc["sha256"]:
                raise SystemExit(f"Frozen document digest mismatch: {doc['path']}")
            if doc["format"] == "pdf":
                source = ROOT / doc["source"]
                if digest(source) != doc["source_sha256"]:
                    raise SystemExit(f"Frozen PDF source digest mismatch: {doc['source']}")
                source_pages = source.read_text().strip().split(PAGE_BREAK)
                actual_pages = [page.extract_text().strip() for page in PdfReader(ROOT / doc["path"]).pages]
                if [page.splitlines() for page in actual_pages] != [
                    [line for line in page.splitlines() if line] for page in source_pages
                ]:
                    raise SystemExit(f"PDF text differs from original: {doc['path']}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rebuild", action="store_true", help="Regenerate PDF bytes before verification")
    args = parser.parse_args()
    if args.rebuild:
        manifest = json.loads((ROOT / "manifest.json").read_text())
        for bundle in manifest["bundles"]:
            for doc in bundle["documents"]:
                if doc["format"] == "pdf":
                    render_pdf(ROOT / doc["source"], ROOT / doc["path"])
    verify_frozen()
    print("Frozen manifest, gold, source hashes and PDF page text verified.")


if __name__ == "__main__":
    main()
