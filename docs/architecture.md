# Architecture and interfaces

```mermaid
flowchart TD
    A["Manifest and frozen file hashes"] --> B["Bounded ingestion and normalized page text"]
    B --> C["Versioned documents, pages and passages"]
    C --> D["SQLite FTS5 table per bundle"]
    Q["Bundle, scope, field and date"] --> D
    D --> E["Top five passages"]
    E --> F["Offline parser or enabled generator"]
    C --> G["Bundle-wide clause verifier"]
    F --> G
    G --> S["Supported value and exact spans"]
    G --> K["Unresolved conflict and opposing spans"]
    G --> I["Insufficient evidence and reason"]
    S --> P["Bundle-scoped page lookup"]
    K --> P
```

Ingestion checks the file hash before decoding. It accepts allowlisted Markdown and PDF paths under the fixture root. PDF pages keep their physical page numbers. Markdown pages are split at the fixture page-break marker. Each version ID identifies the bundle, logical source key and a SHA-256 prefix. Page IDs use one-based page numbers. Span IDs include zero-based, end-exclusive character offsets into the normalized page. Normalization uses Unicode NFC and LF, strips trailing whitespace per line and removes outer blank lines. Exact quote checks use the resulting string, so offsets count Unicode code points.

Each bundle gets its own SQLite FTS5 corpus. The field’s fixed aliases and selected scope form the search expression. The index orders results by BM25 and span ID and returns up to five. Evidence line boundaries follow the full source line. The exported SQLite database stores document hashes, pages, offsets and FTS tables.

The verifier uses the selected party, field, service scope and review date. It reads supported sentence forms inside explicit terms blocks. Start dates are inclusive and end dates are exclusive. Amounts use integer minor units, notice uses calendar days, and renewals use ISO dates. A negative clause can contradict an affirmative clause for the same value. A replacement must appear in an amendment, name an earlier operative clause, match party, field and scope, and take effect within the earlier clause’s applicability interval. The review cites the resulting value and its lineage. Competing applicable values remain conflicting without explicit precedence.

The verifier checks the full selected bundle for disagreements and required evidence. A result can emit only spans present in the top five. If the retrieved set lacks required evidence for a value or conflict, it returns an abstention with `required_evidence_outside_retrieval`. A malformed, unsupported or unverifiable proposal also abstains.

## Local API

| Method and route | Meaning |
| --- | --- |
| `GET /bundles` | Bundle IDs, titles, fictional entities, scopes and generator availability |
| `POST /questions` | One field result for a supported question form |
| `POST /extractions` | A result for each of the three fields in the same context |
| `GET /bundles/{bundle_id}/evidence/{span_id}` | Citation and full normalized page text in the selected bundle |

Review bodies contain `bundle_id`, `scope` and `as_of` as `YYYY-MM-DD`. Question bodies also contain `question`. Both accept optional `mode`, which defaults to `offline`. Supported question phrases are case-insensitive, tolerate an optional question mark and allow ordinary spacing.

| Field | Accepted text |
| --- | --- |
| Notice period | “notice period”, “what is the notice period”, “how much notice is required” |
| Monthly fee | “monthly fee”, “what is the monthly fee”, “what is the recurring charge” |
| Renewal date | “renewal date”, “what is the renewal date”, “when does the service renew” |

A supported result has a typed value, machine-readable reason and citations. Conflicting results have a null value and opposing citations. Insufficient results have a null value and no citations. Extraction retains the individual field statuses even when its aggregate status indicates conflict or missing evidence. Responses carry a request ID and index version. Valid JSON POSTs require `Content-Type: application/json` and a content length within 4 KiB.

## Optional generator

With owner authorization for the request and its cost, set `EVIDENCE_ENABLE_GENERATOR=1`, `OPENAI_API_KEY` and `EVIDENCE_OPENAI_MODEL` in the API process environment. Choose a Chat Completions model that supports JSON mode. Restart `make api`, then choose the generator in the UI or send `"mode":"generator"` in the review request. A key alone leaves the service in offline mode.

The model receives the typed question context and up to five immutable excerpts from the selected synthetic bundle. The request supplies the JSON field contract and no tools. The adapter parses responses against the same Pydantic schema and rejects output that fails the independent verifier. The application stores no provider response bodies in logs. The test suite checks the HTTP payload and outcomes with a mocked transport. [Chat Completions API reference](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create)
