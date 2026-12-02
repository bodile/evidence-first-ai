from pathlib import Path

import httpx
from streamlit.testing.v1 import AppTest

from evidence_first.schemas import BundlesResponse, EvidenceResponse, ReviewResponse

CONTEXT = {"bundle_id": "amber", "scope": "primary", "as_of": "2030-07-01"}


def test_api_review_and_evidence_roundtrip(client):
    catalog = BundlesResponse.model_validate(client.get("/bundles").json())
    assert len(catalog.bundles) == 12
    response = client.post("/questions", json={**CONTEXT, "question": "How much notice is required?"})
    assert response.status_code == 200
    review = ReviewResponse.model_validate(response.json())
    assert review.request_id == response.headers["X-Request-ID"]
    assert review.index_version == catalog.index_version
    result = review.results[0]
    assert result.value == 30
    citation = result.citations[0]
    source_path = f"/bundles/amber/evidence/{citation.span_id}"
    source = EvidenceResponse.model_validate(client.get(source_path).json())
    assert source.citation == citation
    assert source.page_text[citation.start : citation.end] == citation.quote
    assert client.get(source_path.replace("amber", "birch", 1)).status_code == 404

    response = client.post("/extractions", json=CONTEXT)
    extraction = ReviewResponse.model_validate(response.json())
    assert extraction.status == "insufficient"
    assert [item.field for item in extraction.results] == ["notice_period", "monthly_fee", "renewal_date"]
    assert extraction.results[1].reason == "applicable_evidence_missing"
    pdf = extraction.results[2].citations[0]
    assert client.get(f"/bundles/amber/evidence/{pdf.span_id}").json()["format"] == "pdf"


def test_api_abstention_and_sanitized_errors(client):
    response = client.post("/questions", json={**CONTEXT, "question": "Private text outside contract"})
    assert response.json()["reason"] == "question_outside_supported_forms"
    assert response.json()["results"] == []
    invalid = client.post("/questions", json={**CONTEXT, "question": "private text" * 50})
    assert invalid.status_code == 422 and invalid.json()["code"] == "invalid_request"
    assert "private text" not in invalid.text
    for invalid_date in (0, "2030-02-30", "2030-03-01T00:00:00"):
        assert client.post("/extractions", json={**CONTEXT, "as_of": invalid_date}).status_code == 422
    assert client.post("/extractions", json={**CONTEXT, "bundle_id": "../gold"}).status_code == 422
    assert client.post("/extractions", json={**CONTEXT, "bundle_id": "unknown"}).status_code == 404
    assert client.post("/extractions", content=b"x").status_code == 415
    assert client.post("/extractions", json={"padding": "x" * 5000}).status_code == 413


def test_streamlit_states_and_source_viewer(client, monkeypatch):
    def to_local_api(method, url, *, json, **_kwargs):
        return client.request(method, httpx.URL(url).path, json=json)

    monkeypatch.setattr(httpx, "request", to_local_api)
    script = Path(__file__).parents[1] / "app" / "streamlit_app.py"
    ui = AppTest.from_file(str(script)).run()
    assert not ui.exception
    ui.button[0].click().run()
    assert ui.success[0].value == "Supported · 30 calendar days"
    ui.button[1].click().run()
    assert any("Page 1" in caption.value for caption in ui.caption)
    assert ui.code[0].value in ui.code[1].value
    ui.selectbox[2].select("monthly_fee").run()
    ui.button[0].click().run()
    assert ui.info[0].value == "Insufficient evidence"
    ui.selectbox[0].select("cinder").run()
    ui.selectbox[2].select("notice_period").run()
    ui.button[0].click().run()
    assert ui.warning[0].value == "Conflicting evidence"
    assert len(ui.code) == 2
    ui.selectbox[0].select("birch").run()
    ui.button[0].click().run()
    assert ui.success[0].value == "Supported · 14 calendar days"
    assert "supersedes N01" in "\n".join(code.value for code in ui.code)
    ui.radio[0].set_value("Extract all three fields").run()
    ui.button[0].click().run()
    assert len(ui.subheader) == 3 and not ui.exception
