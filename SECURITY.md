# Security

This demonstration runs on loopback with packaged fictional documents. Use the private channel through which you received the demo to report security issues to the maintainer. Share the request ID, index version and reproduction steps. Keep credentials and unrelated documents private.

The API accepts allowlisted bundle IDs and fixture paths. Ingestion verifies hashes and limits each file to 256 KiB, 10 pages and 12,000 characters per page. Each bundle is limited to 400 indexable passages and each query to five candidates. The API accepts bounded JSON requests. Validation errors avoid echoing submitted values, and the provided server command disables access logs. The UI displays PDF and Markdown page text as plain code blocks.

The offline workflow requires no keys. The optional generator is separately enabled and receives only retrieved excerpts and typed context from the packaged synthetic corpus. The model has no tools and its response must pass the field contract and verifier before any citations are returned.

The trust boundary assumes control of the local checkout and processes. The demo has no authentication, upload service or tenant isolation. Keep the provided loopback binding when running it.
