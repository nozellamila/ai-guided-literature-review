"""One test per rule in RULES.md, each running the real procedure with local stand-ins."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from helpers import ANCHOR, NEGATIVE, caller_from, honest_caller, lookup, review_until, searchers
from lit_review import TOOL_VERSION, records, search, state, steps, xlsx
from lit_review import screen as sc

ROOT = Path(__file__).resolve().parents[1]


def test_every_rule_has_a_test():
    """The self-check: a rule in RULES.md without an existing test fails the suite."""
    rules = (ROOT / "RULES.md").read_text(encoding="utf-8")
    headings = re.findall(r"^### \d+\. .+$", rules, re.M)
    sections = re.split(r"^### \d+\. .+$", rules, flags=re.M)[1:]
    assert len(headings) == len(sections) and headings
    defined = set(re.findall(r"^def (test_\w+)", (ROOT / "tests" / "test_rules.py").read_text(encoding="utf-8"), re.M))
    for heading, body in zip(headings, sections, strict=True):
        named = re.findall(r"tests/test_rules\.py::(test_\w+)", body)
        assert named, f"Rule without a test: {heading}"
        for name in named:
            assert name in defined, f"{heading} names {name}, which does not exist"


# 1
def test_steps_run_in_order(tmp_path):
    folder = tmp_path / "r1"
    steps.new(folder)
    with pytest.raises(state.GateError, match="1. Question"):
        steps.criteria(folder, ["x"], [], ["y"])
    steps.question(folder, "q?", "scope")
    with pytest.raises(state.GateError, match="2. Criteria"):
        steps.run_search(folder, "q", searchers=searchers())


# 2
def test_changed_agreed_file_stops_review(tmp_path):
    folder = review_until(tmp_path / "r2", "known_papers")
    (folder / "2_criteria.md").write_text("Include everything.\n", encoding="utf-8")
    with pytest.raises(state.GateError, match="was changed after step '2. Criteria'"):
        steps.run_search(folder, "q", searchers=searchers())


def test_amend_keeps_old_files_and_reason(tmp_path):
    folder = review_until(tmp_path / "r2b", "known_papers")
    reopened = state.amend(folder, state.load(folder), "criteria", "Added an exclusion for reviews")
    assert reopened == ["criteria", "known_papers"]
    kept = list((folder / "superseded").rglob("2_criteria.md"))
    assert len(kept) == 1
    log = state.load(folder)["log"]
    assert log[-1]["event"] == "amended" and log[-1]["reason"] == "Added an exclusion for reviews"
    with pytest.raises(ValueError, match="needs a reason"):
        state.amend(folder, state.load(folder), "question", "  ")


# 3
def test_question_records_purpose_and_scope(tmp_path):
    folder = tmp_path / "r3"
    steps.new(folder)
    with pytest.raises(steps.StepError, match="Purpose must be"):
        steps.question(folder, "q?", "whatever")
    steps.question(folder, "Does X affect Y?", "claim")
    text = (folder / "1_question.md").read_text(encoding="utf-8")
    assert "claim" in text and "Titles and abstracts only" in text


# 4
def test_criteria_require_evidence_against(tmp_path):
    folder = review_until(tmp_path / "r4", "question")
    with pytest.raises(steps.StepError, match="AGAINST"):
        steps.criteria(folder, ["human studies"], [], [])
    steps.criteria(folder, ["human studies"], [], ["studies finding no effect"])
    assert "AGAINST" in (folder / "2_criteria.md").read_text(encoding="utf-8")


# 5
def test_known_papers_required_and_checked(tmp_path):
    folder = review_until(tmp_path / "r5", "criteria")
    with pytest.raises(steps.StepError, match="At least one must-find"):
        steps.known_papers(folder, [], [], lookup=lookup)
    with pytest.raises(steps.StepError, match="not a DOI"):
        steps.known_papers(folder, ["not-a-doi"], [], lookup=lookup)
    with pytest.raises(steps.StepError, match="was not found"):
        steps.known_papers(folder, ["10.1000/typo"], [], lookup=lookup)
    steps.known_papers(folder, [ANCHOR], [NEGATIVE], lookup=lookup)
    assert state.is_closed(state.load(folder), "known_papers")


# 6
def test_every_query_version_recorded(tmp_path):
    folder = review_until(tmp_path / "r6", "known_papers")
    steps.run_search(folder, "first try", searchers=searchers(openalex=[], europepmc=[]))
    steps.run_search(folder, "second try", searchers=searchers())
    versions = [json.loads(x) for x in (folder / "4_search" / "queries.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [v["query"] for v in versions] == ["first try", "second try"]
    assert (folder / "4_search" / "query.txt").read_text(encoding="utf-8").strip() == "second try"


def test_too_many_records_stops(tmp_path):
    folder = review_until(tmp_path / "r6b", "known_papers")

    def too_many(query, limit):
        raise search.TooManyRecords(f"OpenAlex: 5000 records match, above the limit of {limit}.")

    with pytest.raises(steps.StepError, match="5000 records match"):
        steps.run_search(folder, "broad", searchers={"openalex": too_many, "europepmc": lambda q, n: []})
    assert not state.is_closed(state.load(folder), "search")


# 7
def test_missing_must_find_keeps_search_open(tmp_path):
    folder = review_until(tmp_path / "r7", "known_papers")
    without_anchor = [r for r in searchers()["openalex"]("", 0) if r["doi"] != ANCHOR]
    result = steps.run_search(folder, "narrow", searchers=searchers(openalex=without_anchor, europepmc=[]))
    assert result["closed"] is False and result["missing"] == [ANCHOR]
    assert not state.is_closed(state.load(folder), "search")


# 8
def test_duplicates_merge_on_title_not_doi_alone():
    recs = [
        {"source": "a", "source_id": "1", "doi": "10.1/x", "title": "<i>Same</i> paper"},
        {"source": "b", "source_id": "2", "doi": "", "title": "Same paper"},
        {"source": "a", "source_id": "3", "doi": "10.9/supplement", "title": "First unrelated abstract"},
        {"source": "a", "source_id": "4", "doi": "10.9/supplement", "title": "Second unrelated abstract"},
        {"source": "a", "source_id": "5", "doi": "10.9/supplement", "title": "Third unrelated abstract"},
    ]
    merged, folds = records.merge(recs)
    assert len(merged) == 4 and len(folds) == 1
    assert sorted(merged[0]["sources"]) == ["a", "b"]


def test_proceedings_contents_dropped_and_counted(tmp_path):
    folder = review_until(tmp_path / "r8", "search")
    counts = json.loads((folder / "4_search" / "count.json").read_text(encoding="utf-8"))
    assert counts["dropped_toc"] == 1 and counts["retrieved"] == 5 and counts["merged"] == 3


# 9
def test_screener_prompt_holds_only_criteria_and_records(tmp_path):
    prompts: list[str] = []
    folder = review_until(tmp_path / "r9", "screen", caller=honest_caller(prompts))
    question = json.loads((folder / "1_question.json").read_text(encoding="utf-8"))["text"]
    for p in prompts:
        assert "recruitment threshold rises" not in p  # the question's own wording never reaches the screener
        assert question not in p
        assert "must-find" not in p.lower() and "known paper" not in p.lower()
        assert "AGAINST" in p  # the criteria do


def test_every_call_recorded_and_raw_kept(tmp_path):
    folder = review_until(tmp_path / "r9b", "screen")
    manifest = [json.loads(x) for x in (folder / "5_screen" / "manifest.jsonl").read_text(encoding="utf-8").splitlines()]
    assert manifest and all({"model", "prompt_sha256", "tokens_in", "at", "rids"} <= set(m) for m in manifest)
    assert len(list((folder / "5_screen" / "raw").glob("*.txt"))) == len(manifest)


# 10
def test_two_screens_read_different_orders(tmp_path):
    prompts: list[str] = []
    folder = review_until(tmp_path / "r10", "search")
    recs = [{"rid": f"R{i:04d}", "title": f"t{i}", "abstract": "a"} for i in range(1, 21)]
    a = [r["rid"] for r in sc.order_for(recs, "A", 7)]
    b = [r["rid"] for r in sc.order_for(recs, "B", 7)]
    assert a != b and sorted(a) == sorted(b)
    steps.set_screener(folder, "B", "another-model", base_url="https://example.org/v1", key_name="OTHER_KEY")
    steps.run_screen(folder, caller=honest_caller(prompts))
    snap = json.loads((folder / "5_screen" / "screen_settings.json").read_text(encoding="utf-8"))
    assert snap["screeners"]["B"]["model"] == "another-model" and snap["chosen_by"]["screeners.B"] == "researcher"
    assert snap["screeners"]["A"]["model"] != snap["screeners"]["B"]["model"]


# 11
def test_misquote_sets_aside_only_that_answer(tmp_path):
    # Screener B includes the "older adults" record with words that are not in its abstract.
    def b_misquotes(rid, title, abstract, model):
        include = "motor unit" in title.lower()
        if include and "older" in title.lower() and model == "model-b":
            return (True, "a sentence that is not in any abstract")
        return (include, abstract.split(".")[0] if include else "")

    folder = review_until(tmp_path / "r11", "search")
    steps.set_screener(folder, "B", "model-b")
    steps.run_screen(folder, caller=caller_from(b_misquotes))
    steps.run_check(folder)
    report = json.loads((folder / "6_check.json").read_text(encoding="utf-8"))
    rid = next(r["rid"] for r in steps.load_records(folder) if "older" in r["title"].lower())

    assert report["result"] == "PASS"
    assert report["flagged"] == [{"side": "B", "rid": rid, "why": "quoted words that are not in the abstract"}]
    assert any("set aside" in c and rid in c for c in report["caveats"])
    assert report["n_compared"] == report["n_records"] - 1

    steps.present(folder)
    page_html = (folder / "7_results.html").read_text(encoding="utf-8")
    assert 'data-flag="1"' in page_html and "set aside" in page_html
    sheet = xlsx.read(folder / "7_decision_sheet.xlsx")
    first = sheet[1]
    assert first[0] == rid and "quote not found" in first[steps.SHEET_HEADER.index("Quote check")]


def test_quote_check_ignores_typography_not_wording():
    from lit_review.quotes import quote_ok

    abstract = "The mean firing rate (FR<sub>MEAN</sub>) versus recruitment threshold was analysed. Torque fell by 5%."
    assert quote_ok("mean firing rate (FR_MEAN) versus recruitment threshold was analysed", abstract) is True
    assert quote_ok("versus recruitment threshold was analysed. ... Torque fell by 5%", abstract) is True
    assert quote_ok("mean firing rate versus recruitment threshold was analysed", abstract) is False  # a word dropped
    assert quote_ok("The drug reduced torque by 5% and raised the firing rate", abstract) is False
    assert quote_ok("", abstract) is None


# 12
def test_must_find_excluded_by_both_fails(tmp_path):
    def misses_anchor(rid, title, abstract, model):
        return (False, "")

    folder = review_until(tmp_path / "r12", "check", caller=caller_from(misses_anchor))
    report = json.loads((folder / "6_check.json").read_text(encoding="utf-8"))
    assert report["result"] == "FAIL" and any("excluded by both" in f for f in report["failures"])


def test_must_find_with_false_quote_fails(tmp_path):
    def anchor_misquoted(rid, title, abstract, model):
        include = "motor unit" in title.lower()
        if include and "threshold" in title.lower():
            return (True, "a sentence that is not in any abstract")
        return (include, abstract.split(".")[0] if include else "")

    folder = review_until(tmp_path / "r12c", "check", caller=caller_from(anchor_misquoted))
    report = json.loads((folder / "6_check.json").read_text(encoding="utf-8"))
    assert report["result"] == "FAIL" and any("never with a real quote" in f for f in report["failures"])


def test_must_exclude_included_fails(tmp_path):
    def includes_everything(rid, title, abstract, model):
        return (True, abstract.split(".")[0])

    folder = review_until(tmp_path / "r12b", "check", caller=caller_from(includes_everything))
    report = json.loads((folder / "6_check.json").read_text(encoding="utf-8"))
    assert report["result"] == "FAIL" and any("Must-exclude" in f for f in report["failures"])


# 13
def test_low_agreement_is_reported_not_failed(tmp_path):
    def b_includes_older_too(rid, title, abstract, model):
        sentence = next((s.strip() for s in re.split(r"(?<=\.)\s+", abstract) if "recruitment threshold" in s), "")
        if "older" in title.lower():
            return (model == "other", sentence if model == "other" else "")
        return ("motor unit" in title.lower(), sentence if "motor unit" in title.lower() else "")

    folder = review_until(tmp_path / "r13", "search")
    steps.set_screener(folder, "B", "other")
    steps.run_screen(folder, caller=caller_from(b_includes_older_too))
    report = steps.run_check(folder)
    assert report["raw_agreement"] < 1 and report["result"] == "PASS"


# 14
def test_page_shows_every_record_and_caveats(tmp_path):
    folder = review_until(tmp_path / "r14", "present")
    html = (folder / "7_results.html").read_text(encoding="utf-8")
    for r in steps.load_records(folder):
        assert f"<td>{r['rid']}</td>" in html
    assert "not validated" in html and "Scopus" in html and "Not searched" in html


def test_left_out_source_listed_as_not_searched(tmp_path):
    folder = review_until(tmp_path / "r14b", "known_papers")
    steps.set_sources(folder, ["openalex"])
    steps.run_search(folder, "q", searchers=searchers())
    steps.run_screen(folder, caller=honest_caller())
    steps.run_check(folder)
    steps.present(folder)
    html = (folder / "7_results.html").read_text(encoding="utf-8")
    assert "Europe PMC (left out by the researcher)" in html


# 15
def test_decision_needs_reason(tmp_path):
    folder = review_until(tmp_path / "r15", "present")
    with pytest.raises(steps.StepError, match="needs a reason"):
        steps.decide(folder, "R0001", "adopt", "  ")
    with pytest.raises(steps.StepError, match="Decision must be"):
        steps.decide(folder, "R0001", "maybe", "why")
    row = steps.decide(folder, "R0001", "adopt", "Reports the relation directly")
    assert row["via"] == "chat" and (folder / "8_results_with_decisions.html").is_file()


def test_no_decision_after_failed_check(tmp_path):
    def misses_anchor(rid, title, abstract, model):
        return (False, "")

    folder = review_until(tmp_path / "r15b", "present", caller=caller_from(misses_anchor))
    with pytest.raises(state.GateError, match="check failed"):
        steps.decide(folder, "R0001", "adopt", "reason")


def test_blank_sheet_cell_keeps_decision(tmp_path):
    folder = review_until(tmp_path / "r15c", "present")
    first = steps.load_records(folder)[0]["rid"]
    steps.decide(folder, first, "adopt", "kept on purpose")
    sheet = folder / "8_decision_sheet.xlsx"
    rows = xlsx.read(sheet)
    header, body = rows[0], rows[1:]
    dcol = header.index("DECISION")
    for row in body:
        while len(row) <= dcol + 2:
            row.append("")
        row[dcol] = ""  # the researcher cleared every decision cell
    xlsx.write(tmp_path / "returned.xlsx", header, body)
    steps.import_sheet(folder, tmp_path / "returned.xlsx")
    assert steps.current_decisions(folder)[first]["decision"] == "adopt"


# 16
def test_nothing_found_reported_only_when_checked(tmp_path):
    def none(rid, title, abstract, model):
        return (False, "")

    folder = review_until(tmp_path / "r16", "present", caller=caller_from(none))
    report = json.loads((folder / "6_check.json").read_text(encoding="utf-8"))
    html = (folder / "7_results.html").read_text(encoding="utf-8")
    assert report["nothing_found"] and report["result"] == "FAIL"
    assert "checked result for the sources" not in html  # an unchecked empty result is not presented as one


# 17
def test_no_key_written_to_review(tmp_path, monkeypatch):
    secret = "sk-test-0123456789-secret-value"
    monkeypatch.setenv("GEMINI_API_KEY", secret)
    folder = review_until(tmp_path / "r17", "present")
    for path in folder.rglob("*"):
        if path.is_file():
            assert secret.encode() not in path.read_bytes(), f"key found in {path.name}"


# 18
def test_review_records_versions(tmp_path):
    folder = review_until(tmp_path / "r18", "present")
    st = state.load(folder)
    assert st["tool_version"] == TOOL_VERSION and st["rules_version"] == steps.rules_version()
    for name, step in st["steps"].items():
        assert step["tool_version"] == TOOL_VERSION and step["rules_version"] == steps.rules_version(), name
    html = (folder / "7_results.html").read_text(encoding="utf-8")
    assert f"rules_version&quot;: &quot;{steps.rules_version()}&quot;" in html
    assert f"tool_version&quot;: &quot;{TOOL_VERSION}&quot;" in html
