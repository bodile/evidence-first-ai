# Offline evaluation

## Protocol

The source hashes, six-family split and all 48 original labels were committed in `e3b20d6` before the retrieval and verification implementation. The development split was exercised before the first locked evaluation of implementation commit `a49adb6`. The locked evaluation covers six bundles and 24 tasks.

Required evidence recall measures whether **all** required spans for a task appeared in the first five results. Tasks with no required spans are excluded from that denominator. Field accuracy compares status and typed value for each task. Complete result accuracy also requires the exact gold citation set. Exact citation validity checks each emitted citation against the immutable normalized page. The task-level variant tests whether every citation emitted for a cited task is valid.

Supported coverage is the count of supported outputs divided by all tasks. Incorrect supported results count supported outputs with a wrong status, value or evidence set, divided by all supported outputs. Latency measures retrieval and the complete in-process field review. It excludes browser and network transport.

## Corrected frozen labels

| Metric | Development | Locked evaluation | All |
| --- | ---: | ---: | ---: |
| All-required recall@5 | 23/23 | 23/23 | 46/46 |
| Exact citation validity | 29/29 | 30/30 | 59/59 |
| Cited tasks with all citations valid | 23/23 | 23/23 | 46/46 |
| Field accuracy | 24/24 | 24/24 | 48/48 |
| Complete result accuracy | 24/24 | 24/24 | 48/48 |
| Supported coverage | 20/24 | 20/24 | 40/48 |
| Incorrect supported outputs | 0/20 | 0/20 | 0/40 |

Locked evaluation status confusion, with gold on rows and emitted status on columns.

| Gold | Supported | Insufficient | Conflicting |
| --- | ---: | ---: | ---: |
| Supported | 20 | 0 | 0 |
| Insufficient | 0 | 1 | 0 |
| Conflicting | 0 | 0 | 3 |

On a local macOS arm64 run with Python 3.12.7 and SQLite 3.45.3, the locked split had retrieval p50/p95 of approximately 0.027/0.055 ms and total review p50/p95 of 0.047/0.093 ms across 24 tasks. The complete 48-task CLI run took approximately 0.03 seconds after installation.

## Locked annotation correction

The first run scored **23/24** on locked field and complete result accuracy, and **47/48** across both splits. It disagreed with the original label on `juniper-alternate`. The gold label listed a 51-day notice period for 2030-02-20. The agreement’s 51-day clause and the amendment’s 41- and 42-day clauses all apply on that date. The 40-day supersession takes effect on 2030-06-01. The verified response cited the three active, disagreeing passages.

Commit `90f2700` changed that one label to conflicting and marked all three passages as required. The source documents, splits, retrieval and verifier remained the same for the rerun. The earlier label and its fingerprint remain in Git. [Agreement N01](../fixtures/originals/juniper-agreement.md#L11) · [Amendment F11 and F12](../fixtures/originals/juniper-amendment.md#L6-L7)

## Reproducibility

`make repeat` uses seed 317 for both runs. The tolerance is exact agreement on input and config fingerprints, the index version, candidate order, field outputs and citation coordinates. Timing can vary. Each complete run must stay within the 120-second smoke budget after dependency installation.

`make check` verifies PDF page mappings, normalization, corpus fingerprints, regression cases and the FastAPI and Streamlit contracts. The regression suite checks that missing sides and an unretrieved supersession anchor cause abstention, even when the retrieved snippets look sufficient. It also checks wrong-scope, wrong-party, wrong-field, out-of-effect, negative, malformed and cross-bundle citations. Measured reliability applies to the authored scenarios.
