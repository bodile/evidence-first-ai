import json

import httpx

from evidence_first.extract import Reviewer
from evidence_first.providers import OpenAIGenerator, configured_generator
from evidence_first.retrieve import retrieve
from evidence_first.schemas import Reason, Target


def test_gate_requires_flag_credential_and_model():
    required = {
        "EVIDENCE_ENABLE_GENERATOR": "1",
        "OPENAI_API_KEY": "mock-only",
        "EVIDENCE_OPENAI_MODEL": "mock-model",
    }
    assert configured_generator(required) is not None
    for name in required:
        assert configured_generator({key: value for key, value in required.items() if key != name}) is None


def test_provider_only_sends_retrieved_passages_and_verifies_output(index):
    target = Target(bundle_id="birch", scope="primary", as_of="2030-07-01", field="notice_period")
    expected = Reviewer(index).review(target)

    def simulate(request):
        assert request.url.host == "api.openai.com"
        assert request.headers["authorization"] == "Bearer mock-only"
        payload = json.loads(request.content)
        assert not {"tools", "functions", "web_search_options"}.intersection(payload)
        assert payload["store"] is False
        message = json.loads(payload["messages"][1]["content"])
        assert [item["citation"]["span_id"] for item in message["excerpts"]] == [
            item.citation.span_id for item in retrieve(index, target)
        ]
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": expected.model_dump_json()},
                    }
                ]
            },
        )

    generator = OpenAIGenerator("mock-only", "mock-model", transport=httpx.MockTransport(simulate))
    assert Reviewer(index, generator).review(target, "generator") == expected


def test_provider_invalid_payload_and_unavailable_service_abstain(index):
    target = Target(bundle_id="amber", scope="primary", as_of="2030-07-01", field="notice_period")
    valid = Reviewer(index).review(target).model_dump(mode="json")

    def provider(response):
        return OpenAIGenerator("mock-only", "mock-model", transport=httpx.MockTransport(lambda _: response))

    for invalid in (
        {**valid, "value": 500},
        {**valid, "instruction": "extra key"},
        {**valid, "value": "30"},
    ):
        response = httpx.Response(
            200,
            json={"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(invalid)}}]},
        )
        result = Reviewer(index, provider(response)).review(target, "generator")
        assert result.reason == Reason.REJECTED and not result.citations

    assert (
        Reviewer(index, provider(httpx.Response(503))).review(target, "generator").reason
        == Reason.UNAVAILABLE
    )
    assert Reviewer(index).review(target, "generator").reason == Reason.UNAVAILABLE
