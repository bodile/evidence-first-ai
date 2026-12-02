# Review walkthrough

Run `make api` and `make ui` before opening [the local app](http://127.0.0.1:8501). The screenshots show the running Streamlit app using the local FastAPI service, the packaged corpus and the offline adapter.

Set the scope to **primary** and the date to **2030-07-01** for all four examples.

### Verified notice period

**Studio Workshop A**, notice period. Open source 1 to see the Markdown agreement text and exact span for 30 calendar days.

![Supported notice and its cited page](supported-notice.png)

### Missing fee

**Studio Workshop A**, monthly fee. The response abstains because the review context has no applicable affirmative fee clause.

![Insufficient evidence for the monthly fee](missing-fee.png)

### Unresolved conflict

**Arc Dispatch C**, notice period. The agreement and amendment list different periods with no explicit replacement. Both passages are visible.

![Conflict with two cited passages](unresolved-conflict.png)

### Explicit amendment

**Relay Lane B**, notice period. The effective amendment sets 14 calendar days and expressly supersedes the earlier 21-day clause. The citations include both passages.

![Verified amendment with its cited page](explicit-amendment.png)

### Structured review and PDF lookup

Choose **Studio Workshop A** and **Extract all three fields**. The renewal date has a citation to page 2 of the PDF schedule. Opening it displays the normalized page text and the citation's character range.

The same review is available through the API:

```sh
curl -fsS http://127.0.0.1:8000/extractions \
  -H 'Content-Type: application/json' \
  --data '{"bundle_id":"amber","scope":"primary","as_of":"2030-07-01"}'
```

Copy a returned `span_id` into `GET /bundles/amber/evidence/{span_id}` to resolve its page. To ask any of the four example questions, POST to `/questions` with that same context and a `question` field. The relevant bundle IDs are `amber`, `cinder` and `birch`.
