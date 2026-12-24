"""The hosted-model path, exercised against a stand-in client. No network."""
import asyncio
import importlib
import sys
import types

import pytest

anthropic = pytest.importorskip("anthropic")
pytest.importorskip("pydantic_settings", reason="needs the API's settings module")


class Block:
    def __init__(self, type_, text=""):
        self.type, self.text = type_, text


class Response:
    def __init__(self, stop_reason="end_turn", text='{"findings": [], "not_assessed": []}'):
        self.stop_reason, self.model = stop_reason, "claude-opus-5-6"
        self.content = [Block("thinking"), Block("text", text)] if text is not None else []
        self.usage = types.SimpleNamespace(input_tokens=10, output_tokens=5)


class FakeClient:
    def __init__(self, result):
        self.result, self.calls = result, []
        self.beta = types.SimpleNamespace(messages=types.SimpleNamespace(create=self._create))

    async def _create(self, **kwargs):
        self.calls.append(kwargs)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


@pytest.fixture
def service(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    from app.services import llm
    monkeypatch.setattr(llm.settings, "LLM_PROVIDER", "anthropic")
    return llm.LLMService()


def run(service, result):
    client = FakeClient(result)
    out = asyncio.run(service._anthropic_json("prompt", {"type": "object"}, "system", client=client))
    return out, client


def test_hosted_defaults(service):
    assert service.provider == "anthropic" and service.model == "claude-opus-5-6"
    assert service.fact_limit > 60 and service.excerpt_limit > 4


def test_request_shape(service):
    out, client = run(service, Response())
    call = client.calls[0]
    assert call["model"] == "claude-opus-5-6"
    assert call["output_config"]["format"] == {"type": "json_schema", "schema": {"type": "object"}}
    assert call["output_config"]["effort"] == "high"
    assert call["fallbacks"] == "default" and call["betas"] == ["server-side-fallback-2026-07-01"]
    assert "temperature" not in call and "thinking" not in call
    assert out == {"text": '{"findings": [], "not_assessed": []}', "model": "claude-opus-5-6", "cut_off": False,
                   "tokens": (10, 5)}


def test_stops_that_carry_no_usable_answer(service):
    assert "declined" in run(service, Response("refusal"))[0]["error"]
    assert "expected format" in run(service, Response("schema_enforcement_failed"))[0]["error"]
    assert "no answer" in run(service, Response(text=None))[0]["error"]
    assert run(service, Response("max_tokens"))[0]["cut_off"] is True


def test_missing_credentials_are_reported_not_raised(service):
    out, _ = run(service, TypeError("Could not resolve authentication method. Expected the api_key to be set"))
    assert "ANTHROPIC_API_KEY" in out["error"]


# ---- OpenAI ----

openai = pytest.importorskip("openai")


class OAResponse:
    def __init__(self, text='{"findings": [], "not_assessed": []}', status="completed", reason=None, refusal=False):
        self.model, self.status, self.output_text = "gpt-6.2-sol", status, text
        self.incomplete_details = types.SimpleNamespace(reason=reason) if reason else None
        part = types.SimpleNamespace(type="refusal" if refusal else "output_text")
        self.output = [types.SimpleNamespace(content=[part])]
        self.usage = types.SimpleNamespace(input_tokens=10, output_tokens=5)


class OAClient:
    def __init__(self, result):
        self.result, self.calls = result, []
        self.responses = types.SimpleNamespace(create=self._create)

    async def _create(self, **kwargs):
        self.calls.append(kwargs)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


@pytest.fixture
def oa_service(monkeypatch):
    from app.services import llm
    monkeypatch.setattr(llm.settings, "LLM_PROVIDER", "openai")
    return llm.LLMService()


def oa_run(service, result):
    client = OAClient(result)
    return asyncio.run(service._openai_json("prompt", {"type": "object"}, "system", client=client)), client


def test_openai_is_the_default_and_reads_widely(oa_service):
    from app.core.config import Settings
    assert Settings.model_fields["LLM_PROVIDER"].default == "openai"
    assert oa_service.model == "gpt-6.2-sol" and oa_service.hosted
    assert oa_service.fact_limit > 60 and oa_service.excerpt_limit > 4


def test_openai_request_shape(oa_service):
    out, client = oa_run(oa_service, OAResponse())
    call = client.calls[0]
    assert call["model"] == "gpt-6.2-sol" and call["instructions"] == "system" and call["input"] == "prompt"
    assert call["text"]["format"]["type"] == "json_schema" and call["text"]["format"]["strict"] is True
    assert call["text"]["format"]["schema"] == {"type": "object"}
    assert call["reasoning"] == {"effort": "medium"}
    assert out["text"] and out["cut_off"] is False and "error" not in out


def test_openai_cut_off_refusal_and_empty(oa_service):
    out, _ = oa_run(oa_service, OAResponse(status="incomplete", reason="max_output_tokens"))
    assert out["cut_off"] is True
    out, _ = oa_run(oa_service, OAResponse(refusal=True))
    assert "declined" in out["error"]
    out, _ = oa_run(oa_service, OAResponse(text=""))
    assert "no answer" in out["error"]


def test_openai_failure_is_reported_not_swallowed(oa_service):
    out, _ = oa_run(oa_service, RuntimeError("The api_key client option must be set"))
    assert "OPENAI_API_KEY" in out["error"]


def test_strict_schema_lists_every_property_as_required():
    from app.grounding.findings import schema_for
    s = schema_for([{"id": "R1"}], [{"id": "E1"}], strict=True)
    item = s["properties"]["findings"]["items"]
    assert set(item["required"]) == set(item["properties"]) and item["additionalProperties"] is False
    assert set(s["required"]) == set(s["properties"])


def test_openai_embeddings_keep_order_and_skip_blanks(monkeypatch):
    from app.services import embeddings
    monkeypatch.setattr(embeddings.settings, "EMBEDDING_PROVIDER", "openai")
    service = embeddings.EmbeddingService()
    calls = []

    class Emb:
        async def create(self, **kw):
            calls.append(kw)
            data = [types.SimpleNamespace(index=i, embedding=[float(len(t))]) for i, t in enumerate(kw["input"])]
            return types.SimpleNamespace(data=list(reversed(data)))

    out = asyncio.run(service._openai_batch(["a", "", "ccc"], 10, client=types.SimpleNamespace(embeddings=Emb())))
    assert out == [[1.0], None, [3.0]]
    assert calls[0]["dimensions"] == 768 and calls[0]["model"] == "text-embedding-3-small"


def test_a_planned_job_runs_on_its_own_model_and_says_what_it_used(monkeypatch):
    from app.services import llm
    monkeypatch.setattr(llm.settings, "LLM_PROVIDER", "openai")
    service = llm.LLMService(plan={"fire_safety": {"model": "gpt-6.1-terra", "effort": "high"}})
    assert service.choice("accessibility").model == "gpt-6.2-sol"      # other jobs keep the default
    choice = service.choice("fire_safety")

    client = OAClient(OAResponse())
    asyncio.run(service._openai_json("prompt", {"type": "object"}, None, client=client, choice=choice))
    assert client.calls[0]["model"] == "gpt-6.1-terra" and client.calls[0]["reasoning"] == {"effort": "high"}

    async def answered(prompt, schema, system_prompt, client=None, choice=None):
        return {"text": '{"findings": [], "not_assessed": []}', "model": choice.model, "cut_off": False,
                "tokens": (1000, 100)}
    monkeypatch.setattr(service, "_openai_json", answered)
    out = asyncio.run(service.analyze_compliance("fire_safety", {}, [], []))
    assert out["success"] and out["model"] == "gpt-6.1-terra" and out["effort"] == "high"
    assert out["usage"]["input_tokens"] == 1000 and out["usage"]["cost_usd"] == 0.0015 and out["usage"]["calls"] == 1


def test_a_mistyped_plan_stops_the_service(monkeypatch):
    from app.services import llm
    monkeypatch.setattr(llm.settings, "MODEL_PLAN", '{"fire_safety": {"effort": "extreme"}}')
    with pytest.raises(ValueError, match="MODEL_PLAN"):
        llm.LLMService()
