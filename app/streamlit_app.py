from datetime import date

import httpx
import streamlit as st

from evidence_first.schemas import (
    BundlesResponse,
    EvidenceResponse,
    FieldName,
    FieldResult,
    Money,
    Reason,
    ReviewResponse,
    Status,
)

FIELD_LABELS = {
    FieldName.NOTICE: "Notice period",
    FieldName.FEE: "Monthly fee",
    FieldName.RENEWAL: "Renewal date",
}
QUESTIONS = {
    FieldName.NOTICE: "What is the notice period?",
    FieldName.FEE: "What is the monthly fee?",
    FieldName.RENEWAL: "When does the service renew?",
}
STATUS_LABELS = {
    Status.SUPPORTED: "Supported",
    Status.INSUFFICIENT: "Insufficient evidence",
    Status.CONFLICTING: "Conflicting evidence",
}
MESSAGES = {
    Reason.APPLICABLE: "An applicable clause supports this value.",
    Reason.SUPERSEDED: "An effective amendment expressly replaces the cited earlier clause.",
    Reason.MISSING: "The bundle did not provide verified affirmative evidence for this field and scope.",
    Reason.CONFLICT: "Applicable clauses disagree and no verified amendment resolves the disagreement.",
    Reason.INCOMPLETE: "The search did not return every span needed to verify the result.",
    Reason.REJECTED: "The proposed result failed verification.",
    Reason.UNAVAILABLE: "The optional generator is unavailable.",
    Reason.UNSUPPORTED: "Choose a notice period, renewal date or monthly fee question.",
}
API_URL = "http://127.0.0.1:8000"


def request(method: str, path: str, payload: dict | None = None) -> bytes:
    response = httpx.request(
        method, f"{API_URL.rstrip('/')}{path}", json=payload, timeout=30, trust_env=False
    )
    response.raise_for_status()
    return response.content


def display_value(value: object) -> str:
    if isinstance(value, Money):
        major, minor = divmod(value.minor_units, 100)
        return f"{value.currency} {major:,}.{minor:02d}"
    if type(value) is int:
        return f"{value} calendar days"
    return str(value)


def show_result(result: FieldResult, review: ReviewResponse) -> None:
    st.subheader(FIELD_LABELS[result.field])
    status_box = {
        Status.SUPPORTED: st.success,
        Status.CONFLICTING: st.warning,
        Status.INSUFFICIENT: st.info,
    }
    message = STATUS_LABELS[result.status]
    if result.value is not None:
        message += f" · {display_value(result.value)}"
    status_box[result.status](message)
    st.write(MESSAGES[result.reason])
    for number, citation in enumerate(result.citations, 1):
        st.code(citation.quote, language=None, wrap_lines=True)
        if st.button(
            f"Open cited page {citation.page_number} · source {number}",
            key=f"{review.request_id}-{result.field}-{citation.span_id}",
        ):
            st.session_state["selected_evidence"] = citation.span_id
        if st.session_state.get("selected_evidence") != citation.span_id:
            continue
        try:
            path = f"/bundles/{review.context.bundle_id}/evidence/{citation.span_id}"
            source = EvidenceResponse.model_validate_json(request("GET", path))
            if source.index_version != review.index_version or source.citation != citation:
                st.error("The source index changed. Run the review again.")
                continue
            st.caption(
                f"{source.document_key.title()} · {source.format.upper()}"
                f" · Page {source.citation.page_number}"
                f" · Characters {citation.start}–{citation.end}"
            )
            st.code(source.page_text, language=None, wrap_lines=True)
        except (httpx.HTTPError, ValueError):
            st.error("The evidence page could not be loaded.")


def main() -> None:
    st.set_page_config(page_title="Agreement evidence review")
    st.title("Agreement evidence review")
    st.caption("Review fictional service agreements and inspect the source for each finding.")
    try:
        catalog = BundlesResponse.model_validate_json(request("GET", "/bundles"))
    except (httpx.HTTPError, ValueError):
        st.error("The local review API is unavailable. Start it with make api.")
        return
    by_id = {bundle.id: bundle for bundle in catalog.bundles}
    bundle_id = st.selectbox("Agreement bundle", list(by_id), format_func=lambda key: by_id[key].title)
    bundle = by_id[bundle_id]
    st.caption(bundle.entity)
    scope = st.selectbox("Service scope", bundle.scopes)
    day = st.date_input("Review as of", value=date(2030, 7, 1))
    workflow = st.radio("Review type", ("Ask a question", "Extract all three fields"), horizontal=True)
    field = (
        st.selectbox("Question", list(QUESTIONS), format_func=QUESTIONS.get)
        if workflow.startswith("Ask")
        else None
    )
    mode = "offline"
    if catalog.generator_configured:
        mode = st.radio("Adapter", ("offline", "generator"), horizontal=True)
    if st.button("Run review", type="primary"):
        payload = {"bundle_id": bundle_id, "scope": scope, "as_of": day.isoformat(), "mode": mode}
        path = "/extractions"
        if field is not None:
            path = "/questions"
            payload["question"] = QUESTIONS[field]
        st.session_state.pop("review", None)
        st.session_state.pop("selected_evidence", None)
        try:
            result = ReviewResponse.model_validate_json(request("POST", path, payload))
            st.session_state["review"] = result
            st.session_state["review_mode"] = mode
        except (httpx.HTTPError, ValueError):
            st.error("Review failed. Check that the local API is running.")
    review = st.session_state.get("review")
    if review is None or st.session_state.get("review_mode") != mode:
        return
    active_field = review.results[0].field if len(review.results) == 1 else None
    if (review.context.bundle_id, review.context.scope, review.context.as_of, active_field) != (
        bundle_id,
        scope,
        day,
        field,
    ):
        return
    for result in review.results:
        show_result(result, review)
    st.caption(f"Request {review.request_id} · Index {review.index_version[:12]}")


if __name__ == "__main__":
    main()
