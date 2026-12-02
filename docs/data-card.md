# Fixture data card

The corpus contains 12 original fictional service agreement bundles. Each has a two-page Markdown agreement, a two-page text-layer PDF schedule and a one-page Markdown amendment. Across the 36 documents there are 60 pages. The PDF originals are plain text stored alongside the Markdown under `fixtures/originals/`.

| Split | Bundles | Families | Tasks |
| --- | ---: | --- | ---: |
| Development | 6 | workshop, dispatch, lab | 24 |
| Locked evaluation | 6 | bay, loft, dock | 24 |

Each family has two layout variants assigned to the same split. Families share a controlled clause grammar and some field vocabulary. The bundle split tests new fixture families within this grammar.

Every task specifies a bundle, field, scope and review date. The gold record gives a value where supported, a disposition and the spans required to establish it. Supersession tasks require the earlier clause and its amendment. Conflicts require each applicable side. Missing fee tasks have no required spans.

The corpus includes different scopes, dates, polarity and party names, plus instruction-like notes and one clause shaped like an operative term in a notes section. These are deliberate review decoys. The text and names were authored for the project, and the PDFs derive from the included originals. The manifest records source rights, document SHA-256 digests and each PDF's source digest. Fixture material is included in the proposed MIT licensing terms, subject to owner approval before publication. [Fixture manifest](../fixtures/manifest.json)

## Reproduction and limits

```sh
uv run --locked --offline --no-sync python scripts/build_fixtures.py
uv run --locked --offline --no-sync python scripts/build_fixtures.py --rebuild
```

The rebuild uses the locked ReportLab dependency and recreates PDF bytes from the packaged text. Both commands verify the frozen corpus and PDF page text. Changes to documents, labels or splits require an explicit new benchmark revision. [Freeze record](../fixtures/freeze.json)

The synthetic vocabulary, short documents, consistent clause grammar and limited field types make this a test of the demo contract within its scenario. Scans, handwriting, tables as fields, uploaded documents, general prose interpretation, additional currencies, implicit precedence and legal interpretation are outside the evaluated coverage.
