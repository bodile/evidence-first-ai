# Evidence First

Review fictional service agreements and trace each finding to the exact passage that supports it. Select a bundle, scope and review date, then ask a question or extract all three fields. Open any citation to read its original page text.

The local reviewer handles notice periods, monthly fees and renewal dates. It returns a supported value, an explanation of insufficient evidence, or the passages on each side of an unresolved conflict.

## Quickstart

Install Python 3.12, [uv](https://docs.astral.sh/uv/getting-started/installation/) and Make. From the repository root, run:

```sh
uv sync --locked
make demo
make check
make repeat
```

Dependency installation uses PyPI. The Make targets use the installed environment offline. `make demo` prints the absolute path to `artifacts/run-summary.json`. The summary records the resolved configuration, corpus and lockfile hashes, scores, timing and completion checks. It links to the run’s per-task results, four demo cases and SQLite snapshot.

To open the reviewer, start `make api` and `make ui` in separate terminals from the repository root. Open [the local review app](http://127.0.0.1:8501) or [the API reference](http://127.0.0.1:8000/docs).

## Try four review cases

Use the **primary** scope and **2030-07-01** as the review date.

| Bundle | Question | Result |
| --- | --- | --- |
| Studio Workshop A | Notice period | Supported, 30 calendar days |
| Studio Workshop A | Monthly fee | Insufficient evidence |
| Arc Dispatch C | Notice period | Conflicting, 18 and 33 calendar days |
| Relay Lane B | Notice period | Supported, 14 calendar days, with the original 21-day clause and the explicit amendment cited |

To check a text-layer PDF, select **Studio Workshop A**, run **Extract all three fields**, then open the renewal date’s cited page. [Screenshots and API examples](docs/demo/README.md)

## How it works

```mermaid
flowchart LR
    A["Fictional Markdown and PDF"] --> B["Normalize and index by bundle"]
    U["Streamlit review"] --> C["FastAPI"]
    C --> D["Retrieve five ranked passages"]
    B --> D
    D --> E["Extract a typed field result"]
    E --> F["Verify against the bundle and exact page text"]
    B --> F
    F --> U
```

## Measured results

The corrected locked evaluation matched **24/24 gold tasks** and resolved **30/30 emitted citations** exactly. Retrieval returned all required spans for **23/23 tasks that required evidence**. The reviewer emitted **20 supported results**, with **0 judged incorrect**. An annotation correction changed one score from the first locked run. [Evaluation protocol, original score and correction](docs/evaluation.md)

The benchmark uses a small authored corpus and a controlled clause grammar. PDF support requires a text layer. The review date filters clause applicability, and the question API accepts the forms listed in the [architecture notes](docs/architecture.md). The demo handles packaged fixtures only. [Data card and limitations](docs/data-card.md)

An optional OpenAI adapter uses the same verifier. It requires explicit enablement, an API key and a model. [Optional adapter setup](docs/architecture.md#optional-generator)

[Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Proposed MIT license](docs/proposed-mit.md)
