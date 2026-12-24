"""
Which model does which job, and what a call costs.

One default model runs every check (LLM_PROVIDER, OPENAI_MODEL, OPENAI_EFFORT and
their Anthropic twins). MODEL_PLAN changes that for single jobs, for example

    MODEL_PLAN={"fire_safety": {"effort": "high"}, "accessibility": {"model": "gpt-6.1-terra"}}

A job is a check type (fire_safety, accessibility, ...). A change belongs here
only after the evaluation set shows it is worth it: see docs/model-strategy.md.
"""

import json
from dataclasses import dataclass
from typing import Any, Dict, Optional

PROVIDERS = ("openai", "anthropic", "ollama")
EFFORTS = ("low", "medium", "high", "xhigh", "max")

# US dollars per million tokens (input, output), list prices read on PRICES_AS_OF.
# A model that is not listed still runs; its cost is shown as unknown.
PRICES_AS_OF = "2026-12-24"
PRICES: Dict[str, tuple] = {
    "gpt-6.3-astra": (8.00, 40.00),
    "gpt-6.2-sol": (2.00, 10.00),
    "gpt-6.1-sol": (2.00, 10.00),
    "gpt-6.1-terra": (1.00, 5.00),
    "gpt-6-luna": (0.10, 0.50),
    "claude-fable-5-2": (8.00, 40.00),
    "claude-opus-5-6": (4.00, 20.00),
    "claude-sonnet-5-6": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}


@dataclass(frozen=True)
class Choice:
    """The model a job runs on."""
    provider: str
    model: str
    effort: Optional[str] = None

    @property
    def hosted(self) -> bool:
        return self.provider in ("openai", "anthropic")

    def label(self) -> str:
        return f"{self.model} ({self.effort})" if self.effort and self.hosted else self.model


def provider_of(model: str) -> Optional[str]:
    """The provider a model name belongs to, when the name says so."""
    name = (model or "").lower()
    if name.startswith("claude-"):
        return "anthropic"
    if name.startswith(("gpt-", "o1", "o3", "o4")):
        return "openai"
    return None


def parse_plan(text: Any) -> Dict[str, Dict[str, str]]:
    """
    MODEL_PLAN as a dict of job -> changes. Raises ValueError with a message a
    person can act on, so a typing mistake stops the server at start instead of
    quietly running every check on the default model.
    """
    if text is None or text == "" or text == {}:
        return {}
    if isinstance(text, str):
        try:
            text = json.loads(text)
        except ValueError as e:
            raise ValueError(f"MODEL_PLAN is not valid JSON: {e}")
    if not isinstance(text, dict):
        raise ValueError("MODEL_PLAN must be an object of job -> {provider, model, effort}")

    plan: Dict[str, Dict[str, str]] = {}
    for job, change in text.items():
        if not isinstance(change, dict):
            raise ValueError(f"MODEL_PLAN[{job}] must be an object")
        unknown = set(change) - {"provider", "model", "effort"}
        if unknown:
            raise ValueError(f"MODEL_PLAN[{job}] has unknown keys: {', '.join(sorted(unknown))}")
        if "provider" in change and change["provider"] not in PROVIDERS:
            raise ValueError(f"MODEL_PLAN[{job}].provider must be one of {', '.join(PROVIDERS)}")
        if "effort" in change and change["effort"] not in EFFORTS:
            raise ValueError(f"MODEL_PLAN[{job}].effort must be one of {', '.join(EFFORTS)}")
        if "model" in change and not (isinstance(change["model"], str) and change["model"].strip()):
            raise ValueError(f"MODEL_PLAN[{job}].model must be a model name")
        plan[str(job)] = {k: str(v).strip() for k, v in change.items()}
    return plan


def choice_for(job: Optional[str], defaults: Dict[str, Choice], default_provider: str,
               plan: Optional[Dict[str, Dict[str, str]]] = None) -> Choice:
    """
    The model for a job: the default, changed by the plan's "default" entry and
    then by the job's own entry.

    `defaults` holds the configured model of each provider, so a job moved to
    another provider without naming a model gets that provider's default.
    """
    choice = defaults[default_provider]
    for key in ("default", job):
        change = (plan or {}).get(key) if key else None
        if not change:
            continue
        provider = change.get("provider") or provider_of(change.get("model", "")) or choice.provider
        base = choice if provider == choice.provider else defaults[provider]
        choice = Choice(provider, change.get("model") or base.model, change.get("effort") or base.effort)
    return choice


def cost_usd(model: Optional[str], input_tokens: Any, output_tokens: Any) -> Optional[float]:
    """List-price cost of a call; None for a model whose price is not known."""
    price = PRICES.get(_price_key(model))
    if price is None or input_tokens is None or output_tokens is None:
        return None
    return round((int(input_tokens) * price[0] + int(output_tokens) * price[1]) / 1_000_000, 6)


def _price_key(model: Optional[str]) -> str:
    """A dated snapshot name (gpt-6.2-sol-2026-09-01) is priced as its model."""
    name = (model or "").lower()
    if name in PRICES:
        return name
    return next((known for known in sorted(PRICES, key=len, reverse=True) if name.startswith(known + "-")), name)


def usage_of(model: Optional[str], input_tokens: Any, output_tokens: Any,
             seconds: Optional[float] = None) -> Dict[str, Any]:
    """What one call used, in the shape stored with a check."""
    usage: Dict[str, Any] = {
        "calls": 1,
        "input_tokens": int(input_tokens or 0),
        "output_tokens": int(output_tokens or 0),
        "cost_usd": cost_usd(model, input_tokens or 0, output_tokens or 0),
    }
    if seconds is not None:
        usage["seconds"] = round(seconds, 1)
    return usage


def add_usage(total: Optional[Dict[str, Any]], usage: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Sum of two usage records. An unknown cost makes the total unknown, never too low."""
    if not usage:
        return dict(total or {})
    if not total:
        return dict(usage)
    out = {
        "calls": total.get("calls", 0) + usage.get("calls", 0),
        "input_tokens": total.get("input_tokens", 0) + usage.get("input_tokens", 0),
        "output_tokens": total.get("output_tokens", 0) + usage.get("output_tokens", 0),
    }
    a, b = total.get("cost_usd"), usage.get("cost_usd")
    out["cost_usd"] = None if a is None or b is None else round(a + b, 6)
    if "seconds" in total or "seconds" in usage:
        out["seconds"] = round(total.get("seconds", 0) + usage.get("seconds", 0), 1)
    return out
