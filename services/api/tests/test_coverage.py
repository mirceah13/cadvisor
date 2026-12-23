"""Coverage of a check that runs fixed rules and then the model."""
import pytest

pytest.importorskip("pydantic_settings", reason="needs the API's settings module")
pytest.importorskip("sqlalchemy")

from app.services.analysis import combine_coverage  # noqa: E402

RULES = {"status": "assessed", "method": "rules", "files_read": 2, "findings": 7, "checks_performed": ["legend"]}


def test_both_passes_are_counted_together():
    model = {"status": "assessed", "method": "model_grounded", "model": "m", "findings": 3,
             "discarded": [{"title": "x", "reason": "y"}], "not_assessed": []}
    c = combine_coverage(RULES, model)
    assert c["method"] == "rules_and_model" and c["status"] == "assessed"
    assert (c["rule_findings"], c["model_findings"], c["findings"]) == (7, 3, 10)
    assert c["files_read"] == 2 and c["discarded"] and c["model"] == "m"


@pytest.mark.parametrize("status", ["not_assessed", "failed"])
def test_a_model_pass_that_did_not_run_stays_visible(status):
    model = {"status": status, "reason": "no credit", "findings": 0, "action": "add_regulation"}
    c = combine_coverage(RULES, model)
    assert c["status"] == "assessed" and c["method"] == "rules" and c["findings"] == 7
    assert c["model_pass"] == {"status": status, "reason": "no credit", "action": "add_regulation"}
