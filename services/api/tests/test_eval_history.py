"""Scores of the evaluation set over time."""
import json

from app.grounding.eval_history import change, entry, load, table


def report(when, passed=17, cases=17, model=None, language="en", label="rules", read_failed=0, untranslated=0):
    summary = {"cases": cases, "skipped": 0,
               "rules": {"cases_passed": passed, "cases": cases, "missed": cases - passed, "unexpected": 0},
               "read": {"cases": 1, "checks": 5, "failed": read_failed},
               "writing": {"language": language, "findings": 50, "untranslated": untranslated, "unfilled": 0,
                           "cases_reporting_differently": 0}}
    out = {"when": when, "label": label, "language": language, "summary": summary,
           "rulebooks": [{"id": "ro-fire-p118", "version": "1.2.0"}]}
    if model:
        out["model"] = {"provider": "openai", "model": "gpt-6.2-sol", "effort": "medium"}
        summary["model"] = {"cases_passed": model, "cases": 6, "findings": 9, "discarded": 2, "grounded_rate": 0.818,
                            "missed": 6 - model, "false_alarms": 0, "wrong_language": 0,
                            "usage": {"cost_usd": 0.0612, "seconds": 80.0}}
    return out


def test_a_run_becomes_one_line():
    line = entry(report("2026-12-25T10:00:00+00:00", model=6, label="live"), commit="abc1234", note="after the prompt change")
    assert line["kind"] == "live" and line["commit"] == "abc1234" and line["note"] == "after the prompt change"
    assert line["rulebooks"] == {"ro-fire-p118": "1.2.0"} and line["rules"] == {"passed": 17, "cases": 17, "missed": 0, "unexpected": 0}
    assert line["read"] == {"checks": 5, "failed": 0} and line["writing"]["untranslated"] == 0
    assert line["model"]["name"] == "gpt-6.2-sol" and line["model"]["passed"] == 6 and line["model"]["cost_usd"] == 0.0612
    plain = entry(report("2026-12-25T10:00:00+00:00"))
    assert plain["kind"] == "rules" and "model" not in plain and "note" not in plain
    json.dumps(line)


def test_the_file_is_read_oldest_first_and_bad_lines_are_left_out():
    text = "\n".join([json.dumps(entry(report("2026-12-25T10:00:00+00:00"))), "not a record", "[]", "",
                      json.dumps(entry(report("2026-12-24T10:00:00+00:00")))])
    assert [line["when"][:10] for line in load(text)] == ["2026-12-24", "2026-12-25"] and load("") == []


def test_a_run_is_marked_against_the_last_one_like_it():
    first = entry(report("2026-12-20T10:00:00+00:00", model=6, label="live"))
    rules = entry(report("2026-12-21T10:00:00+00:00", passed=16))
    worse = entry(report("2026-12-22T10:00:00+00:00", model=4, label="live"))
    assert change(first, []) == "" and change(rules, [first]) == ""          # nothing like it before
    assert change(worse, [first, rules]) == "worse"
    assert change(entry(report("2026-12-23T10:00:00+00:00", model=5, label="live")), [first, rules, worse]) == "better"
    assert change(entry(report("2026-12-23T10:00:00+00:00")), [rules]) == "better"
    assert change(entry(report("2026-12-23T10:00:00+00:00", passed=16, read_failed=1)), [rules]) == "worse"
    romanian = entry(report("2026-12-23T10:00:00+00:00", language="ro", untranslated=2))
    assert change(romanian, [rules]) == ""                                    # another language is another series
    assert change(entry(report("2026-12-24T10:00:00+00:00", language="ro")), [rules, romanian]) == "better"


def test_the_table_shows_every_run_with_its_scores():
    lines = [entry(report("2026-12-20T10:00:00+00:00", model=6, label="live")),
             entry(report("2026-12-22T10:00:00+00:00", model=4, label="live")),
             entry(report("2026-12-23T10:00:00+00:00", language="ro", label="rules-ro", untranslated=2))]
    out = table(lines).splitlines()
    assert out[0].split()[:4] == ["When", "Run", "Lang", "Rulebook"] and len(out) == 5
    assert "2026-12-20 10:00" in out[2] and "17/17" in out[2] and "gpt-6.2-sol medium" in out[2] and "6/6" in out[2]
    assert "82%" in out[2] and "$0.061" in out[2] and "5/5" in out[2] and " ok " in out[2]
    assert out[3].endswith("worse") and "4/6" in out[3]
    assert " ro " in out[4] and "2 wrong" in out[4]
    assert "No run has been recorded" in table([])
