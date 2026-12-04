"""One test per rule in RULES.md, each running the real procedure with local stand-ins."""

from __future__ import annotations

import functools
import hashlib
import json
import os
import re
import urllib.parse
import urllib.request
from pathlib import Path

import pytest
from helpers import (
    ANCHOR,
    NEGATIVE,
    OPENALEX_RECORDS,
    caller_from,
    honest_caller,
    local_model_service,
    lookup,
    reply,
    review_until,
    scripted_caller,
    searchers,
)
from lit_review import TOOL_VERSION, net, records, search, state, steps, xlsx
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


def test_every_source_searches_titles_and_abstracts(tmp_path):
    query = "motor unit AND recruitment threshold"  # the query review_until saves
    folder = review_until(tmp_path / "r6c", "present")

    version = json.loads((folder / "4_search" / "queries.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert version["sent"] == {"openalex": f"title_and_abstract.search:{query}", "europepmc": f"TITLE_ABS:({query})"}
    # The requests the real searchers build carry exactly the recorded text.
    openalex = urllib.parse.parse_qs(urllib.parse.urlsplit(search._openalex_url(query, 1, None)).query)
    assert openalex["filter"] == [version["sent"]["openalex"]]
    assert search._europepmc_params(query, 1, "lite")["query"] == version["sent"]["europepmc"]
    html = (folder / "7_results.html").read_text(encoding="utf-8")
    assert f"<code>TITLE_ABS:({query})</code>" in html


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
        assert "Write every `reason` in English" in p  # the review's language, nothing else from it


def test_every_call_recorded_and_raw_kept(tmp_path):
    folder = review_until(tmp_path / "r9b", "screen")
    manifest = [json.loads(x) for x in (folder / "5_screen" / "manifest.jsonl").read_text(encoding="utf-8").splitlines()]
    fields = {"model", "prompt_sha256", "tokens_in", "at", "rids", "batch_index", "try", "finish_reason", "usage", "reply_file"}
    assert manifest and all(fields <= set(m) for m in manifest)
    assert len(list((folder / "5_screen" / "raw").glob("*.txt"))) == len(manifest)
    for m in manifest:
        assert (folder / "5_screen" / m["reply_file"]).is_file()
        assert m["reply_file"] == f"raw/{m['side']}_b{m['batch_index']:04d}_try{m['try']}.txt"
    snap = json.loads((folder / "5_screen" / "screen_settings.json").read_text(encoding="utf-8"))
    assert snap["procedure"] == steps.screening_procedure()
    # The prompt's checksum does not depend on how a computer stores line endings.
    unified = sc.PROMPT_PATH.read_bytes().replace(b"\r\n", b"\n")
    assert snap["procedure"]["prompt_template_sha256"] == hashlib.sha256(unified).hexdigest()


def test_records_shown_with_plain_spacing():
    from lit_review.quotes import quote_ok

    abstract = (
        "Soleus thresholds were lower (p < 0.0001). Firing rates rose​ with force "
        "(14.0 ± 0.25 pulses/s; P ≤ 0.029; Δ = 3 μV at 37 °C).\n\tContração voluntária."
    )
    shown = sc.shown_text({"title": "Motor units", "abstract": abstract}, 3000)
    assert shown == (
        "Title: Motor units\nAbstract: Soleus thresholds were lower (p < 0.0001). Firing rates rose with force "
        "(14.0 +/- 0.25 pulses/s; P <= 0.029; Delta = 3 muV at 37 degC). Contração voluntária."
    )
    assert shown.isascii() is False  # accented letters stay; only spacing and symbols change
    assert all(ch.isascii() or ch.isalpha() for ch in shown)
    # A quote copied from what was shown passes; one that changes a word does not.
    assert quote_ok("discharge was faster", shown) is False
    assert quote_ok("thresholds were lower (p < 0.0001)", shown) is True
    assert quote_ok("(14.0 +/- 0.25 pulses/s; P <= 0.029", shown) is True
    assert quote_ok("thresholds were higher (p < 0.0001)", shown) is False


def test_compatibility_forms_shown_as_ordinary_characters():
    import unicodedata

    from lit_review.quotes import quote_ok

    # Subscript letters are letters, so they once slipped past the plain-character rule; a screener
    # then looped copying "MUAPₐₘₚ" until its reply was cut off, on every try.
    for ch, plain in zip("ₐₘₚᵣₛᵃⁿº²ﬁＡ", ["a", "m", "p", "r", "s", "a", "n", "o", "2", "fi", "A"], strict=True):
        assert sc.plain_text(ch) == plain
    for ch in "éçãñüÉ":
        assert sc.plain_text(ch) == ch  # accented letters are kept
    assert sc.plain_text("é") == "é"  # in their composed form

    abstract = "EMG was decomposed to extract MU recruitment thresholds (RT), action potential amplitudes (MUAPₐₘₚ), and mean firing rates (MFR)."
    shown = sc.shown_text({"title": "Effects of the metaboreflex on motor unit behavior profiles", "abstract": abstract}, 3000)
    assert "amplitudes (MUAPamp), and" in shown
    assert quote_ok("action potential amplitudes (MUAPamp), and mean firing rates (MFR)", shown) is True
    assert quote_ok("action potential amplitudes (MUAP), and mean firing rates (MFR)", shown) is False
    assert quote_ok("action potential sizes (MUAPamp), and mean firing rates (MFR)", shown) is False

    # Over every character there is: what the screener is shown is plain ASCII, or a letter or
    # accent that has no plainer form.
    for cp in range(0x110000):
        if 0xD800 <= cp <= 0xDFFF:
            continue
        for c in sc.plain_text(chr(cp)):
            assert c.isascii() or (unicodedata.category(c)[0] in "LM" and unicodedata.normalize("NFKC", c) == c), hex(cp)


def _stuck_batch_rids() -> list[str]:
    return (
        "R0390 R0015 R0209 R0208 R0930 R0863 R0462 R0693 R0778 R0077 R0389 R0526 R0855 R0365 R0521 R0571 R0830 R0058 R0850 R0103"
    ).split()


def test_reply_format_requested_and_checked(tmp_path):
    rids = _stuck_batch_rids()

    def verdict(rid):
        return {"rid": rid, "include": False, "quote": "", "reason": "Estudo sem participantes humanos."}

    # The reply shape that stopped a real review: one object per line, one of them broken across two
    # lines. It is refused, never stitched back together.
    lines = [json.dumps(verdict(r), ensure_ascii=False) for r in rids]
    lines[6] = lines[6][:-1] + "\n}"
    with pytest.raises(sc.ScreenError, match="not valid JSON"):
        sc.parse_reply("\n".join(lines), rids)
    # The other shape from that review: a well-formed reply that stops two records early.
    with pytest.raises(sc.ScreenError, match="left out 2 record"):
        sc.parse_reply(reply([verdict(r) for r in rids[:18]]), rids)
    # A complete structured reply is accepted, every record once.
    assert set(sc.parse_reply(reply([verdict(r) for r in rids]), rids)) == set(rids)
    # Repeated, strange, or wrongly typed answers are refused, as are wrappers and extra fields.
    bad_replies = {
        "twice": reply([verdict(r) for r in rids[:19]] + [verdict(rids[0])]),
        "not in the batch": reply([verdict(r) for r in rids[:19]] + [verdict("R9999")]),
        "true or false": reply([verdict(r) for r in rids[:19]] + [{**verdict(rids[19]), "include": "yes"}]),
        "only a 'verdicts' list": json.dumps({"verdicts": [verdict(r) for r in rids], "note": "x"}),
        "exactly rid, include": reply([verdict(r) for r in rids[:19]] + [{**verdict(rids[19]), "score": 1}]),
        "must be text": reply([verdict(r) for r in rids[:19]] + [{**verdict(rids[19]), "reason": None}]),
        "not valid JSON": "```json\n" + reply([verdict(r) for r in rids]) + "\n```",
    }
    for message, text in bad_replies.items():
        with pytest.raises(sc.ScreenError, match=re.escape(message)):
            sc.parse_reply(text, rids)

    # Every request asks the service for exactly this batch's records, no more and no fewer.
    calls: list[dict] = []
    folder = review_until(tmp_path / "r9c", "search")
    steps.run_screen(folder, caller=scripted_caller([], calls))
    for call in calls:
        batch = re.findall(r"^### (R\d{4}) ", call["prompt"], re.M)
        schema = call["reply_format"]["json_schema"]
        verdicts = schema["schema"]["properties"]["verdicts"]
        assert call["reply_format"]["type"] == "json_schema" and schema["strict"] is True
        assert verdicts["items"]["properties"]["rid"]["enum"] == batch
        assert verdicts["minItems"] == verdicts["maxItems"] == len(batch)

    # The request that goes out always carries the schema, and settings cannot override it.
    screener = {**sc.DEFAULT_SCREENER, "extra": {"reasoning_effort": "none", "response_format": None, "temperature": 1}}
    body = sc.request_body(screener, "prompt", sc.reply_schema(rids), 16384)
    assert body["response_format"] == sc.reply_schema(rids) and body["temperature"] == 0
    assert body["reasoning_effort"] == "none" and body["max_tokens"] == 16384

    # A batch refused twice stops the screen, keeps both raw replies, and records nothing for it.
    folder = review_until(tmp_path / "r9d", "search")
    with pytest.raises(sc.ScreenError, match="restart-screen"):
        steps.run_screen(folder, caller=scripted_caller(["not json", "still not json"]))
    raw = sorted(p.name for p in (folder / "5_screen" / "raw").glob("*.txt"))
    assert raw == ["A_b0001_try1.txt", "A_b0001_try2.txt"]
    assert not (folder / "5_screen" / "screen_A.jsonl").exists()
    # Running again tries the same batch a third time, filed as such.
    steps.run_screen(folder, caller=scripted_caller([]))
    assert (folder / "5_screen" / "raw" / "A_b0001_try3.txt").is_file()


def test_untested_screening_service_refused(tmp_path):
    folder = review_until(tmp_path / "r9e", "search")
    with pytest.raises(sc.ScreenError, match="has not been tested for enforcing the reply format"):
        steps.set_screener(folder, "B", "some-model", base_url="https://example.org/v1")
    with pytest.raises(sc.ScreenError, match="example.org"):
        sc.request_body({**sc.DEFAULT_SCREENER, "base_url": "https://example.org/v1"}, "p", sc.reply_schema(["R0001"]), 100)
    # A settings file edited by hand does not get past the screen either, and no request is sent.
    cfg = json.loads((folder / "settings.json").read_text(encoding="utf-8"))
    cfg["screeners"]["B"]["base_url"] = "https://example.org/v1"
    (folder / "settings.json").write_text(json.dumps(cfg), encoding="utf-8")
    calls: list[dict] = []
    with pytest.raises(sc.ScreenError, match="example.org"):
        steps.run_screen(folder, caller=scripted_caller([], calls))
    assert calls == []


# 10
def test_two_screens_read_different_orders(tmp_path):
    prompts: list[str] = []
    folder = review_until(tmp_path / "r10", "search")
    recs = [{"rid": f"R{i:04d}", "title": f"t{i}", "abstract": "a"} for i in range(1, 21)]
    a = [r["rid"] for r in sc.order_for(recs, "A", 7)]
    b = [r["rid"] for r in sc.order_for(recs, "B", 7)]
    assert a != b and sorted(a) == sorted(b)
    steps.set_screener(folder, "B", "another-model", key_name="OTHER_API_KEY")
    steps.run_screen(folder, caller=honest_caller(prompts))
    snap = json.loads((folder / "5_screen" / "screen_settings.json").read_text(encoding="utf-8"))
    assert snap["screeners"]["B"]["model"] == "another-model" and snap["chosen_by"]["screeners.B"] == "researcher"
    assert snap["screeners"]["A"]["model"] != snap["screeners"]["B"]["model"]


# 11
def test_screen_does_not_resume_under_another_procedure(tmp_path):
    folder = review_until(tmp_path / "r11a", "search")
    with pytest.raises(sc.ScreenError):
        steps.run_screen(folder, caller=scripted_caller(["bad", "bad"]))
    # A screen started by an earlier version recorded no procedure, or a different one.
    snap_path = folder / "5_screen" / "screen_settings.json"
    for older in (None, {**steps.screening_procedure(), "prompt_template_sha256": "0" * 64}):
        snap = json.loads(snap_path.read_text(encoding="utf-8"))
        snap.pop("procedure", None)
        if older:
            snap["procedure"] = older
        snap_path.write_text(json.dumps(snap), encoding="utf-8")
        calls: list[dict] = []
        with pytest.raises(state.GateError, match="mix two procedures.*restart-screen"):
            steps.run_screen(folder, caller=scripted_caller([], calls))
        assert calls == []


def test_restart_screen_keeps_old_answers_and_reason(tmp_path):
    def b_always_unusable(screener, prompt, reply_format, max_reply_tokens):
        if screener["model"] == "model-b":
            return '{"rid": "R0001",\n "include": false}', {"finish_reason": "stop", "usage": {}}
        return honest_caller()(screener, prompt, reply_format, max_reply_tokens)

    folder = review_until(tmp_path / "r11b", "search")
    steps.set_screener(folder, "B", "model-b")
    with pytest.raises(sc.ScreenError, match="Screener B"):
        steps.run_screen(folder, caller=b_always_unusable)
    with pytest.raises(state.GateError, match="restart-screen"):
        steps.set_screener(folder, "B", "model-c")
    with pytest.raises(ValueError, match="needs a reason"):
        steps.restart_screen(folder, " ")

    out = steps.restart_screen(folder, "Screener B's replies were refused every time for one batch")

    assert out["verdicts_set_aside"] == {"A": 3, "B": 0}
    assert not (folder / "5_screen").exists()
    kept = folder / out["moved_to"]
    assert (kept / "screen_A.jsonl").is_file() and len(list((kept / "raw").glob("B_b0001_try*.txt"))) == 2
    event = state.load(folder)["log"][-1]
    assert event["event"] == "screen_restarted" and event["reason"].startswith("Screener B's replies")

    # The screeners may change now, and both sides start again from the first record.
    steps.set_screener(folder, "B", "model-c")
    calls: list[dict] = []
    steps.run_screen(folder, caller=scripted_caller([], calls))
    sides = [json.loads(x)["side"] for x in (folder / "5_screen" / "manifest.jsonl").read_text(encoding="utf-8").splitlines()]
    assert sides == ["A", "B"] and len(calls) == 2
    steps.run_check(folder)
    steps.present(folder)
    assert "Screener B&#x27;s replies were refused" in (folder / "7_results.html").read_text(encoding="utf-8")

    # A finished screen is not restarted; it is amended, after which the screeners may change again.
    with pytest.raises(state.GateError, match="already finished"):
        steps.restart_screen(folder, "again")
    state.amend(folder, state.load(folder), "screen", "Try a different model for B")
    steps.set_screener(folder, "B", "model-d")


def test_settings_an_older_review_lacks_are_filled_as_tool_defaults(tmp_path):
    # A review created by an earlier version has no setting added since, such as the reply cap.
    folder = review_until(tmp_path / "r11c", "search")
    cfg_path = folder / "settings.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    del cfg["screening"]["max_reply_tokens"]
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")

    calls: list[dict] = []
    steps.run_screen(folder, caller=scripted_caller([], calls))

    assert calls and all(c["max_reply_tokens"] == steps.DEFAULT_SETTINGS["screening"]["max_reply_tokens"] for c in calls)
    snap = json.loads((folder / "5_screen" / "screen_settings.json").read_text(encoding="utf-8"))
    assert snap["screening"]["max_reply_tokens"] == 16384
    assert snap["chosen_by"]["screening.max_reply_tokens"].startswith("tool default")
    assert "screening.batch_size" not in snap["chosen_by"]  # only what was filled in is marked
    assert json.loads(cfg_path.read_text(encoding="utf-8")) == cfg  # the review's own settings untouched
    steps.run_check(folder)
    steps.present(folder)
    assert "screening.max_reply_tokens" in (folder / "7_results.html").read_text(encoding="utf-8")


def test_unchosen_screener_follows_current_default(tmp_path):
    # A review created when the default model was gemini-2.5-flash, no longer offered.
    folder = review_until(tmp_path / "r11e", "search")
    cfg_path = folder / "settings.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    for side in ("A", "B"):
        cfg["screeners"][side]["model"] = "gemini-2.5-flash"
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")
    steps.set_screener(folder, "B", "chosen-model")
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))

    calls: list[dict] = []
    steps.run_screen(folder, caller=scripted_caller([], calls))

    snap = json.loads((folder / "5_screen" / "screen_settings.json").read_text(encoding="utf-8"))
    assert snap["screeners"]["A"] == sc.DEFAULT_SCREENER
    assert snap["chosen_by"]["screeners.A"].startswith("tool default") and "gemini-2.5-flash" in snap["chosen_by"]["screeners.A"]
    assert snap["screeners"]["B"]["model"] == "chosen-model" and snap["chosen_by"]["screeners.B"] == "researcher"
    assert {c["model"] for c in calls} == {sc.DEFAULT_SCREENER["model"], "chosen-model"}
    assert json.loads(cfg_path.read_text(encoding="utf-8")) == cfg  # the review's own settings untouched


def test_screen_with_incomplete_recorded_settings_is_refused(tmp_path):
    # A screen whose recorded settings lack something it needs does not run with a guess.
    folder = review_until(tmp_path / "r11d", "search")
    with pytest.raises(sc.ScreenError):
        steps.run_screen(folder, caller=scripted_caller(["bad", "bad"]))
    snap_path = folder / "5_screen" / "screen_settings.json"
    snap = json.loads(snap_path.read_text(encoding="utf-8"))
    del snap["screening"]["max_reply_tokens"]
    snap_path.write_text(json.dumps(snap), encoding="utf-8")

    calls: list[dict] = []
    with pytest.raises(state.GateError, match=r"lack screening\.max_reply_tokens.*restart-screen"):
        steps.run_screen(folder, caller=scripted_caller([], calls))
    assert calls == []

    steps.restart_screen(folder, "The recorded screen settings were incomplete")
    steps.run_screen(folder, caller=scripted_caller([], calls))
    assert state.is_closed(state.load(folder), "screen")


def test_amend_sets_aside_unfinished_screen(tmp_path):
    honest, calls = honest_caller(), []

    def stops_after_one_batch(screener, prompt, reply_format, max_reply_tokens):
        calls.append(screener["model"])
        if len(calls) > 1:
            raise net.HttpError(429, "daily limit reached")
        return honest(screener, prompt, reply_format, max_reply_tokens)

    folder = review_until(tmp_path / "r11c", "search")
    with pytest.raises(Exception, match="daily limit"):
        steps.run_screen(folder, caller=stops_after_one_batch)
    assert list((folder / "5_screen").glob("screen_*.jsonl"))  # half a screen is on disk
    state.amend(folder, state.load(folder), "criteria", "Narrowed the criteria")
    assert not (folder / "5_screen").exists()  # its answers were given under the old criteria
    assert list((folder / "superseded").rglob("5_screen/screen_*.jsonl"))  # moved, not deleted
    assert state.load(folder)["log"][-1]["set_aside"] == ["5_screen"]
    steps.set_screener(folder, "A", "another-model")  # no longer blocked by the old screen


# 12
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

    abstract = (
        "The mean firing rate (FR<sub>MEAN</sub>) versus recruitment threshold was analysed. "
        "Torque fell by 5% in every participant (p=0.02)."
    )
    assert quote_ok("mean firing rate (FR_MEAN) versus recruitment threshold was analysed", abstract) is True
    assert quote_ok("versus recruitment threshold was analysed. ... Torque fell by 5% in every participant", abstract) is True
    assert quote_ok("Torque fell by 5% in every participant (p = 0.02)", abstract) is True  # spacing only
    assert quote_ok("mean firing rate versus recruitment threshold was analysed", abstract) is False  # a word dropped
    assert quote_ok("The drug reduced torque by 5% and raised the firing rate", abstract) is False
    assert quote_ok("", abstract) is None


def test_quote_check_checks_every_piece_of_an_elided_quote():
    from lit_review.quotes import quote_ok

    abstract = "Firing rates decreased as recruitment threshold increased. Torque was stable across all trials."
    assert quote_ok("Firing rates decreased as recruitment ... Torque was stable across all", abstract) is True
    assert quote_ok("no effect was found in ... firing rates decreased as recruitment threshold increased", abstract) is False
    assert quote_ok("firing rates decreased as recruitment threshold increased ... no effect was found here", abstract) is False
    assert quote_ok("...", abstract) is False


def test_quote_check_needs_five_whole_words_per_part(tmp_path):
    from lit_review.quotes import quote_ok

    abstract = "It is known that firing rates decreased as recruitment threshold increased in all muscles."
    assert quote_ok("muscles", abstract) is False  # one word proves nothing
    assert quote_ok("no ... firing rates decreased as recruitment threshold increased", abstract) is False
    assert quote_ok("unitfiring", "Motor unit firing rates were measured.") is False
    assert quote_ok("own that firing rates decreased", abstract) is False  # letters inside "known"
    assert quote_ok("known that firing rates decreased", abstract) is True

    def short_quote(rid, title, abstract, model):
        include = "motor unit" in title.lower()
        return (include, "the firing rate" if include else "")

    folder = review_until(tmp_path / "r12d", "check", caller=caller_from(short_quote))
    report = json.loads((folder / "6_check.json").read_text(encoding="utf-8"))
    assert report["flagged"] and all("shorter than 5 words" in f["why"] for f in report["flagged"])


# 13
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


# 14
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


# 15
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


# 16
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


def test_decision_follows_its_paper_not_its_number(tmp_path):
    folder = review_until(tmp_path / "r15d", "present")
    older = next(r for r in steps.load_records(folder) if r["doi"] == "10.1000/older")
    old_sheet = tmp_path / "old_sheet.xlsx"
    old_sheet.write_bytes((folder / "7_decision_sheet.xlsx").read_bytes())
    steps.decide(folder, older["rid"], "adopt", "Older adults, ramp contractions")

    state.amend(folder, state.load(folder), "search", "One more record")
    first = dict(OPENALEX_RECORDS[2], source_id="W0", doi="10.1000/aaa", title="A motor unit study that sorts first")
    steps.run_search(folder, "motor unit AND recruitment threshold", searchers=searchers(openalex=[first, *OPENALEX_RECORDS]))
    steps.run_screen(folder, caller=honest_caller())
    steps.run_check(folder)
    steps.present(folder)

    now = {r["doi"]: r["rid"] for r in steps.load_records(folder)}
    assert now["10.1000/older"] != older["rid"]  # the records were renumbered
    decisions = steps.current_decisions(folder)
    assert decisions[now["10.1000/older"]]["reason"] == "Older adults, ramp contractions"
    assert older["rid"] not in decisions  # the paper that took the old number is not decided

    rows = xlsx.read(old_sheet)
    header, body = rows[0], rows[1:]
    row = next(r for r in body if r[0] == older["rid"])
    row += [""] * (len(header) - len(row))
    row[header.index("DECISION")], row[header.index("REASON")] = "discard", "from the old sheet"
    xlsx.write(tmp_path / "returned.xlsx", header, body)
    with pytest.raises(steps.StepError, match="made before"):
        steps.import_sheet(folder, tmp_path / "returned.xlsx")
    assert steps.current_decisions(folder) == decisions  # nothing was recorded from it


# 17
def test_nothing_found_reported_only_when_checked(tmp_path):
    def none(rid, title, abstract, model):
        return (False, "")

    folder = review_until(tmp_path / "r16", "present", caller=caller_from(none))
    report = json.loads((folder / "6_check.json").read_text(encoding="utf-8"))
    html = (folder / "7_results.html").read_text(encoding="utf-8")
    assert report["nothing_found"] and report["result"] == "FAIL"
    assert "checked result for the sources" not in html  # an unchecked empty result is not presented as one


# 18
def test_no_key_written_to_review(tmp_path):
    # The real key path runs: the key is read from a private file by `net.read_key`, and the
    # request is built by `call_model` and `net.request_json`. Only the connection is local.
    name, secret = "REVIEW_TEST_API_KEY", "sk-test-0123456789-secret-value"
    assert name not in os.environ, "the key must come from the file below"
    env_file = tmp_path / "private" / ".env"
    env_file.parent.mkdir()
    env_file.write_text(f"{name}={secret}\n", encoding="utf-8")
    sent = []
    caller = functools.partial(sc.call_model, env_file=env_file, urlopen=local_model_service(sent))
    folder = review_until(tmp_path / "r17", "search")
    for side in ("A", "B"):
        steps.set_screener(folder, side, sc.DEFAULT_SCREENER["model"], key_name=name)

    steps.run_screen(folder, caller=caller)
    steps.run_check(folder)
    steps.present(folder)

    assert sent, "no request went out"
    for req in sent:
        assert req.get_header("Authorization") == "Bearer " + secret
        assert secret not in req.full_url and secret.encode() not in req.data
    for path in folder.rglob("*"):
        if path.is_file():
            assert secret.encode() not in path.read_bytes(), f"key found in {path.name}"


def test_only_api_key_names_are_read_as_keys(tmp_path):
    folder = review_until(tmp_path / "r17b", "search")
    before = (folder / "settings.json").read_bytes()

    with pytest.raises(ValueError, match="'HOME' is not a key name"):
        steps.set_screener(folder, "A", "some-model", key_name="HOME")
    with pytest.raises(ValueError, match="not a key name"):
        net.read_key("PATH")

    assert (folder / "settings.json").read_bytes() == before  # a refused name changes nothing
    steps.set_screener(folder, "A", "some-model", key_name="GEMINI_API_KEY")
    assert steps.settings(folder)["screeners"]["A"]["key_name"] == "GEMINI_API_KEY"


def test_key_never_follows_a_redirect_to_another_host():
    handler = net._SameHostRedirects()
    req = urllib.request.Request("https://api.openalex.org/works", headers={"Authorization": "Bearer secret"})
    with pytest.raises(net.HttpError, match="another address"):
        handler.redirect_request(req, None, 302, "Found", {}, "https://elsewhere.example/works")
    same = handler.redirect_request(req, None, 302, "Found", {}, "https://api.openalex.org/works?page=2")
    assert same.full_url.startswith("https://api.openalex.org/")


# 19
def test_review_records_versions(tmp_path):
    folder = review_until(tmp_path / "r18", "present")
    st = state.load(folder)
    assert st["tool_version"] == TOOL_VERSION and st["rules_version"] == steps.rules_version()
    for name, step in st["steps"].items():
        assert step["tool_version"] == TOOL_VERSION and step["rules_version"] == steps.rules_version(), name
    html = (folder / "7_results.html").read_text(encoding="utf-8")
    assert f"rules_version&quot;: &quot;{steps.rules_version()}&quot;" in html
    assert f"tool_version&quot;: &quot;{TOOL_VERSION}&quot;" in html


def test_one_version_number():
    pyproject = (Path(__file__).resolve().parents[1] / "pyproject.toml").read_text(encoding="utf-8")
    assert re.search(r'^version = "([^"]+)"', pyproject, re.M).group(1) == TOOL_VERSION
    assert net.USER_AGENT == f"ai-guided-literature-review/{TOOL_VERSION}"
