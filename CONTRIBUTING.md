# Contributing

Run `uv sync --locked` from the repository root. Use `make check` for fixture, lint, test and API/UI checks. Use `make repeat` to verify seeded evaluation results. Tests and evaluation run locally after installation.

Keep changes scoped to the review demo. If a change affects the schema or the verifier, update the API and Streamlit workflow together and run the four documented cases. Keep credentials, generated artifacts and any real agreement out of the repository.

When adding or changing fixtures, author the sources from scratch and record their provenance. Preserve template families within one data split. Freeze the corpus and gold annotations before tuning. For an annotation correction, record the old and new labels, the source basis and both measurement results. Preserve the earlier revision in Git.

The MIT license is proposed pending the project owner's approval before publication. [License text](docs/proposed-mit.md)
