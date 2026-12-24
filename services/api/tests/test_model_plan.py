"""Which model runs which check, and what a call costs."""
import pytest

from app.grounding.model_plan import Choice, add_usage, choice_for, cost_usd, parse_plan, usage_of

DEFAULTS = {
    "openai": Choice("openai", "gpt-6.2-sol", "medium"),
    "anthropic": Choice("anthropic", "claude-opus-5-6", "high"),
    "ollama": Choice("ollama", "mistral:7b-instruct"),
}


def test_without_a_plan_every_job_runs_on_the_default():
    assert choice_for("fire_safety", DEFAULTS, "openai") == DEFAULTS["openai"]
    assert choice_for(None, DEFAULTS, "anthropic", {}) == DEFAULTS["anthropic"]


def test_a_plan_changes_single_jobs_only():
    plan = parse_plan('{"fire_safety": {"effort": "high"}, "accessibility": {"model": "gpt-6.1-terra"}}')
    assert choice_for("fire_safety", DEFAULTS, "openai", plan) == Choice("openai", "gpt-6.2-sol", "high")
    assert choice_for("accessibility", DEFAULTS, "openai", plan) == Choice("openai", "gpt-6.1-terra", "medium")
    assert choice_for("general_compliance", DEFAULTS, "openai", plan) == DEFAULTS["openai"]


def test_the_default_entry_applies_to_all_jobs_and_a_job_entry_wins():
    plan = parse_plan({"default": {"effort": "low"}, "fire_safety": {"effort": "high"}})
    assert choice_for("accessibility", DEFAULTS, "openai", plan).effort == "low"
    assert choice_for("fire_safety", DEFAULTS, "openai", plan).effort == "high"


def test_a_job_moved_to_another_provider_takes_that_providers_settings():
    by_name = choice_for("fire_safety", DEFAULTS, "openai", parse_plan({"fire_safety": {"model": "claude-sonnet-5-6"}}))
    assert by_name == Choice("anthropic", "claude-sonnet-5-6", "high")
    by_provider = choice_for("fire_safety", DEFAULTS, "openai", parse_plan({"fire_safety": {"provider": "anthropic"}}))
    assert by_provider == DEFAULTS["anthropic"]
    assert not choice_for("x", DEFAULTS, "openai", parse_plan({"x": {"provider": "ollama"}})).hosted


@pytest.mark.parametrize("bad", [
    "{not json", '["fire_safety"]', '{"fire_safety": "high"}', '{"fire_safety": {"efort": "high"}}',
    '{"fire_safety": {"effort": "extreme"}}', '{"fire_safety": {"provider": "acme"}}', '{"fire_safety": {"model": ""}}',
])
def test_a_mistyped_plan_is_refused_with_a_reason(bad):
    with pytest.raises(ValueError, match="MODEL_PLAN"):
        parse_plan(bad)


def test_an_empty_plan_is_no_plan():
    assert parse_plan(None) == {} and parse_plan("") == {} and parse_plan("{}") == {}


def test_cost_is_list_price_and_unknown_models_have_no_cost():
    assert cost_usd("gpt-6.2-sol", 1_000_000, 100_000) == 3.0
    assert cost_usd("gpt-6.2-sol-2026-09-01", 10_000, 1_000) == 0.03   # a dated snapshot of a known model
    assert cost_usd("some-new-model", 10_000, 1_000) is None
    assert cost_usd("gpt-6.2-sol", None, 5) is None


def test_usage_adds_up_and_an_unknown_cost_stays_unknown():
    a = usage_of("gpt-6.2-sol", 10_000, 1_000, seconds=12.34)
    assert a == {"calls": 1, "input_tokens": 10_000, "output_tokens": 1_000, "cost_usd": 0.03, "seconds": 12.3}
    both = add_usage(a, usage_of("gpt-6.2-sol", 5_000, 500, seconds=4))
    assert both == {"calls": 2, "input_tokens": 15_000, "output_tokens": 1_500, "cost_usd": 0.045, "seconds": 16.3}
    assert add_usage(a, usage_of("some-new-model", 1, 1))["cost_usd"] is None
    assert add_usage(None, a) == a and add_usage(a, None) == a and add_usage(None, None) == {}
