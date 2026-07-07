from __future__ import annotations

import json

import httpx
import pytest

from app.ai.providers.ollama import check_ollama_health, extract_with_ollama
from app.core.errors import TaskOSError


def test_check_ollama_health_lists_available_models() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/tags"
        return httpx.Response(
            200,
            json={"models": [{"name": "qwen3:4b"}, {"name": "qwen3:8b"}]},
            request=request,
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        status = check_ollama_health(base_url="http://ollama.local", client=client)

    assert status.healthy is True
    assert status.available_models == ["qwen3:4b", "qwen3:8b"]
    assert status.error is None


def test_extract_with_ollama_repairs_fenced_json() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/chat"
        payload = json.loads(request.content.decode())
        assert payload["format"] == "json"
        return httpx.Response(
            200,
            json={
                "message": {
                    "content": '```json\n{"candidate_kind":"task","title":"Prepare roadmap recap","hard_deadline":"2026-07-10T18:00:00","estimated_duration_min":45,"priority_score":78,"evidence_quote":"Prepare roadmap recap by Friday"}\n```'
                }
            },
            request=request,
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = extract_with_ollama(
            input_id="input-1",
            input_text="Prepare roadmap recap by Friday.",
            language_hint="en-US",
            source_label="Manual Capture",
            model_name="qwen3:4b",
            base_url="http://ollama.local",
            client=client,
        )

    draft = result["draft_payload"]
    assert draft["candidate_kind"] == "task"
    assert draft["title"]["value"] == "Prepare roadmap recap"
    assert draft["duration"]["estimated_min"] == 45
    assert draft["traceability"]["source_label"] == "Manual Capture"


def test_extract_with_ollama_rejects_invalid_json() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"message": {"content": "not json"}}, request=request)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(TaskOSError) as excinfo:
            extract_with_ollama(
                input_id="input-2",
                input_text="Schedule a planning call tomorrow.",
                language_hint="en-US",
                source_label="Manual Capture",
                model_name="qwen3:4b",
                base_url="http://ollama.local",
                client=client,
            )

    assert excinfo.value.code == "ollama_invalid_json"
