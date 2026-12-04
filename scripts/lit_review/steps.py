"""The eight steps of a review. Each function checks the gate, does its work, writes its files.

Functions that need the network take it as a parameter (`searchers`, `lookup`, `caller`), so the
tests run the real procedure end to end with local stand-ins and no network.
"""

from __future__ import annotations

import json
import random
import re
import shutil
from pathlib import Path

from . import TOOL_VERSION, check, net, page, records, screen, search, state, xlsx

RULES_PATH = Path(__file__).resolve().parents[2] / "RULES.md"
DECISIONS = ["adopt", "discard", "read-full-text", "undecided"]
SOURCES_NOT_SEARCHED = (
    "Scopus, Web of Science, Embase, CINAHL, SPORTDiscus and other subscription databases; "
    "full texts (this version reads titles and abstracts only)."
)
DEFAULT_SETTINGS = {
    "language": "en",
    "search": {"sources": ["openalex", "europepmc"], "limit": 1000},
    "screeners": {"A": dict(screen.DEFAULT_SCREENER), "B": dict(screen.DEFAULT_SCREENER)},
    # A batch reply is about 2,000 tokens; the cap leaves room for 20 long quotes and stops a runaway.
    "screening": {"batch_size": 20, "abstract_chars": 3000, "max_reply_tokens": 16384},
    "chosen_by": {},
}


class StepError(Exception):
    """A step's own input is not acceptable (empty criteria, unknown record, bad decision...)."""


def _close(folder: Path, st: dict, step: str, files: list[str], **detail: object) -> None:
    # Each step records the versions it ran under: a step redone after an update runs new rules,
    # and the review must not claim the old ones.
    state.close(folder, st, step, files, tool_version=TOOL_VERSION, rules_version=rules_version(), **detail)


def rules_version() -> str:
    """The version line of RULES.md, which every review records."""
    m = re.search(r"Rules version:\s*(\S+)", RULES_PATH.read_text(encoding="utf-8"))
    if not m:
        raise StepError("RULES.md has no 'Rules version:' line.")
    return m.group(1)


def _write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def _read_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def _read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def settings(folder: Path) -> dict:
    """The review's current settings."""
    return _read_json(folder / "settings.json")


# ------------------------------------------------------------------------------------ new + settings


def new(folder: Path, language: str = "en") -> dict:
    """Create a review folder with default settings."""
    if language not in page.LABELS:
        raise StepError(f"Language must be one of: {', '.join(page.LABELS)}.")
    st = state.create(folder, rules_version())
    cfg = json.loads(json.dumps(DEFAULT_SETTINGS))
    cfg["language"] = language
    cfg["chosen_by"]["language"] = "researcher"
    _write_json(folder / "settings.json", cfg)
    return st


def set_screener(folder: Path, side: str, model: str, base_url: str | None = None, key_name: str | None = None) -> None:
    """Change one screener before screening starts. Recorded as the researcher's choice."""
    st = state.load(folder)
    if state.is_closed(st, "screen") or (folder / "5_screen" / "screen_settings.json").exists():
        raise state.GateError(
            "Screening has started; screeners can no longer change. To change them, start the screen "
            "over with restart-screen (or amend, once the screen is finished)."
        )
    if side not in ("A", "B"):
        raise StepError("Screener must be A or B.")
    if key_name:
        net.require_key_name(key_name)
    cfg = settings(folder)
    s = cfg["screeners"][side]
    screen.require_structured_host(base_url or s["base_url"])
    s["model"] = model
    if base_url:
        s["base_url"] = base_url
        s["extra"] = {}  # provider-specific options do not carry over to another provider
    if key_name:
        s["key_name"] = key_name
    cfg["chosen_by"][f"screeners.{side}"] = "researcher"
    _write_json(folder / "settings.json", cfg)
    state.log(st, "settings", screener=side, model=model, base_url=s["base_url"])
    state.save(folder, st)


def set_search_limit(folder: Path, limit: int) -> None:
    """Change the most records a search may return before it stops. Before the search only."""
    st = state.load(folder)
    if state.is_closed(st, "search"):
        raise state.GateError("The search is finished; its limit can no longer change (use amend).")
    if limit < 1:
        raise StepError("The limit must be a positive number.")
    cfg = settings(folder)
    cfg["search"]["limit"] = limit
    cfg["chosen_by"]["search.limit"] = "researcher"
    _write_json(folder / "settings.json", cfg)
    state.log(st, "settings", search_limit=limit)
    state.save(folder, st)


def set_sources(folder: Path, sources: list[str]) -> None:
    """Choose which sources the search uses. Before the search only; the page lists the rest as not searched."""
    st = state.load(folder)
    if state.is_closed(st, "search"):
        raise state.GateError("The search is finished; its sources can no longer change (use amend).")
    unknown = [s for s in sources if s not in search.SOURCES]
    if unknown or not sources:
        raise StepError(f"Sources must be one or more of: {', '.join(search.SOURCES)}.")
    cfg = settings(folder)
    cfg["search"]["sources"] = list(dict.fromkeys(sources))
    cfg["chosen_by"]["search.sources"] = "researcher"
    _write_json(folder / "settings.json", cfg)
    state.log(st, "settings", search_sources=cfg["search"]["sources"])
    state.save(folder, st)


# ------------------------------------------------------------------------------------ steps 1 to 3


def question(folder: Path, text: str, purpose: str) -> None:
    """Step 1: the question in one sentence, and whether the review scopes a topic or tests a claim."""
    st = state.load(folder)
    state.require_before(folder, st, "question")
    if not text.strip():
        raise StepError("The question cannot be empty.")
    if purpose not in ("scope", "claim"):
        raise StepError("Purpose must be 'scope' (map a topic) or 'claim' (test a claim).")
    body = (
        f"# Question\n\n{text.strip()}\n\n## Purpose\n\n{purpose}\n\n"
        "## What is read\n\nTitles and abstracts only. Full texts are not read in this version.\n"
    )
    (folder / "1_question.md").write_text(body, encoding="utf-8")
    _write_json(folder / "1_question.json", {"text": text.strip(), "purpose": purpose})
    _close(folder, st, "question", ["1_question.md", "1_question.json"])


def criteria(folder: Path, include: list[str], exclude: list[str], against: list[str]) -> None:
    """Step 2: inclusion and exclusion criteria, and what would count as evidence against."""
    st = state.load(folder)
    state.require_before(folder, st, "criteria")
    include = [c.strip() for c in include if c.strip()]
    exclude = [c.strip() for c in exclude if c.strip()]
    against = [c.strip() for c in against if c.strip()]
    if not include:
        raise StepError("At least one inclusion criterion is needed.")
    if not against:
        raise StepError(
            "Write what would count as evidence AGAINST the idea being reviewed. A review that only "
            "looks for support finds support."
        )
    lines = ["Include a record when it reports:"] + [f"- {c}" for c in include]
    lines += ["", "Exclude a record when:"] + ([f"- {c}" for c in exclude] or ["- (no exclusion criteria)"])
    lines += ["", "Records that would count as evidence AGAINST the idea also meet the criteria and must be included:"]
    lines += [f"- {c}" for c in against]
    (folder / "2_criteria.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    _close(folder, st, "criteria", ["2_criteria.md"])


def known_papers(folder: Path, must_find: list[str], must_exclude: list[str], lookup=search.lookup_doi) -> dict:
    """Step 3: papers the search must find, and papers the screeners must leave out, by DOI.

    Each DOI is looked up so a typo is caught now, not after the search. These papers are never
    shown to the screeners as known papers; to them they are records like any other.
    """
    st = state.load(folder)
    state.require_before(folder, st, "known_papers")
    if not must_find:
        raise StepError("At least one must-find paper is needed: it is how the search proves it reaches the right literature.")
    out: dict[str, list[dict]] = {"must_find": [], "must_exclude": []}
    for role, dois in (("must_find", must_find), ("must_exclude", must_exclude)):
        for raw in dois:
            doi = records.clean_doi(raw)
            if not doi:
                raise StepError(f"{raw!r} is not a DOI (a DOI starts with 10.).")
            meta = lookup(doi)
            if meta is None:
                raise StepError(f"DOI {doi} was not found. Check it for typos.")
            out[role].append(meta)
    overlap = {p["doi"] for p in out["must_find"]} & {p["doi"] for p in out["must_exclude"]}
    if overlap:
        raise StepError(f"A paper cannot be both must-find and must-exclude: {', '.join(sorted(overlap))}.")
    _write_json(folder / "3_known_papers.json", out)
    _close(folder, st, "known_papers", ["3_known_papers.json"])
    return out


# ------------------------------------------------------------------------------------ step 4


SEARCHERS = {"openalex": search.search_openalex, "europepmc": search.search_europepmc}


def run_search(folder: Path, query: str, searchers: dict | None = None) -> dict:
    """Step 4: run the saved query on every source, merge, and check the must-find papers.

    Every attempt is logged as a query version with its counts. The step closes only when every
    must-find paper was retrieved; otherwise the researcher revises the query and runs it again.
    """
    searchers = searchers or SEARCHERS
    st = state.load(folder)
    state.require_before(folder, st, "search")
    if not query.strip():
        raise StepError("The query cannot be empty.")
    cfg = settings(folder)
    known = _read_json(folder / "3_known_papers.json")
    out_dir = folder / "4_search"
    out_dir.mkdir(exist_ok=True)
    version = {"at": state.now(), "query": query, "sources": {}, "sent": {}}
    found: list[dict] = []
    try:
        for source in cfg["search"]["sources"]:
            version["sent"][source] = search.sent_query(source, query)
            got = searchers[source](query, cfg["search"]["limit"])
            version["sources"][source] = len(got)
            found.extend(got)
    except search.TooManyRecords as e:
        version["stopped"] = str(e)
        _append_jsonl(out_dir / "queries.jsonl", version)
        raise StepError(f"{e} Narrow the query, or raise the limit on purpose.") from None
    kept = [r for r in found if not records.is_proceedings_toc(r.get("abstract"))]
    dropped = len(found) - len(kept)
    merged, folds = records.merge(kept)
    for r in merged:
        r["retracted"] = records.is_retracted(r)
    recs = records.assign_ids(merged)
    hits = search.known_paper_hits(recs, known)
    missing = [doi for doi, rid in hits["must_find"].items() if rid is None]
    version.update(retrieved=len(found), dropped_toc=dropped, merged=len(recs), missing_must_find=missing)
    _append_jsonl(out_dir / "queries.jsonl", version)
    if missing:
        state.log(st, "search_attempt", missing_must_find=missing)
        state.save(folder, st)
        return {"closed": False, "missing": missing, **version}
    (out_dir / "query.txt").write_text(query + "\n", encoding="utf-8")
    with (out_dir / "records.jsonl").open("w", encoding="utf-8") as f:
        for r in recs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    counts = {
        "retrieved": len(found),
        "per_source": version["sources"],
        "dropped_toc": dropped,
        "merged": len(recs),
        "duplicates_folded": len(folds),
        "retracted": sum(1 for r in recs if r["retracted"]),
    }
    _write_json(out_dir / "count.json", counts)
    _write_json(out_dir / "known_papers_found.json", hits)
    _write_json(out_dir / "search_settings.json", cfg["search"])
    files = [
        "4_search/query.txt",
        "4_search/records.jsonl",
        "4_search/count.json",
        "4_search/known_papers_found.json",
        "4_search/search_settings.json",
        "4_search/queries.jsonl",
    ]
    _close(folder, st, "search", files)
    return {"closed": True, "missing": [], **version}


def _append_jsonl(path: Path, row: dict) -> None:
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def load_records(folder: Path) -> list[dict]:
    """The records the search closed with."""
    return _read_jsonl(folder / "4_search" / "records.jsonl")


# ------------------------------------------------------------------------------------ step 5


def screening_procedure() -> dict:
    """What makes two screens comparable: tool, rules, prompt template and reply format.

    A screen runs under one procedure from start to end, so both sides, and every batch of a side,
    were judged the same way.
    """
    return {
        "tool_version": TOOL_VERSION,
        "rules_version": rules_version(),
        "prompt_template_sha256": screen.prompt_template_sha256(),
        "reply_format": screen.REPLY_FORMAT,
    }


def _describe(procedure: dict | None) -> str:
    """A screening procedure in a few words, for messages."""
    if not procedure:
        return "tool 0.2.0 or earlier"
    return (
        f"tool {procedure['tool_version']}, rules {procedure['rules_version']}, "
        f"screening prompt {procedure['prompt_template_sha256'][:8]}"
    )


SCREENER_KEYS = ("base_url", "model", "key_name")


def _screening_with_defaults(cfg: dict) -> tuple[dict, dict]:
    """The review's screening settings, with any setting it predates taken from the tool's defaults.

    A review created by an earlier version lacks settings added since. Each one filled in is
    recorded as the tool's default, so the results page never presents it as the researcher's choice.
    """
    screening = dict(cfg.get("screening", {}))
    chosen_by = dict(cfg.get("chosen_by", {}))
    for key, value in DEFAULT_SETTINGS["screening"].items():
        if key not in screening:
            screening[key] = value
            chosen_by[f"screening.{key}"] = (
                f"tool default, filled in by tool {TOOL_VERSION}: the review was created by an earlier "
                "version, without this setting"
            )
    return screening, chosen_by


def _screeners_with_defaults(cfg: dict, chosen_by: dict) -> dict:
    """The review's screeners, with a former tool default moved to the current one.

    A review stores the default screener of the version that created it. When that default is a model
    no longer offered, and the researcher did not choose it, the screener follows the tool's current
    default and is recorded as the tool's default. A researcher's choice, and anything else in the
    settings, is left for the usual checks.
    """
    screeners = {side: dict(s) for side, s in cfg["screeners"].items()}
    for side, s in screeners.items():
        former_default = (
            s.get("model") in screen.FORMER_DEFAULT_MODELS
            and {**s, "model": screen.DEFAULT_SCREENER["model"]} == screen.DEFAULT_SCREENER
        )
        if chosen_by.get(f"screeners.{side}") == "researcher" or not former_default:
            continue
        screeners[side] = dict(screen.DEFAULT_SCREENER)
        chosen_by[f"screeners.{side}"] = (
            f"tool default of tool {TOOL_VERSION}, in place of {s.get('model')}, the default when the review was created"
        )
    return screeners


def _missing_from_snapshot(snap: dict) -> list[str]:
    """Settings a screen needs that its recorded settings lack."""
    needed = [*DEFAULT_SETTINGS["screening"], "language", "seed"]
    missing = [f"screening.{k}" for k in needed if k not in snap.get("screening", {})]
    for side in ("A", "B"):
        s = snap.get("screeners", {}).get(side, {})
        missing += [f"screeners.{side}.{k}" for k in SCREENER_KEYS if k not in s]
    return missing


def run_screen(folder: Path, caller=screen.call_model) -> dict:
    """Step 5: screens A and B. Resumes if interrupted; closes when both sides are complete.

    It refuses to resume a screen that an earlier procedure started, because the two halves would
    not be comparable, and a screen whose recorded settings are incomplete, because the settings
    used would not be on record; `restart_screen` starts it over on record instead. Both checks run
    before any request is sent.
    """
    st = state.load(folder)
    state.require_before(folder, st, "screen")
    snap_path = folder / "5_screen" / "screen_settings.json"
    if snap_path.is_file():
        snap = _read_json(snap_path)
        if snap.get("procedure") != screening_procedure():
            raise state.GateError(
                f"This screen was started under {_describe(snap.get('procedure'))}, and the tool now runs "
                f"{_describe(screening_procedure())}. Continuing would mix two procedures in one screen. "
                "Start it over on record with restart-screen and a reason; nothing is deleted."
            )
    else:
        cfg = settings(folder)
        screening, chosen_by = _screening_with_defaults(cfg)
        screeners = _screeners_with_defaults(cfg, chosen_by)
        for s in screeners.values():
            screen.require_structured_host(s["base_url"])
        snap = {
            "procedure": screening_procedure(),
            "screeners": screeners,
            "screening": {
                **screening,
                "language": cfg["language"],
                "seed": random.SystemRandom().randrange(1, 2**31),
            },
            "chosen_by": chosen_by,
        }
    missing = _missing_from_snapshot(snap)
    if missing:
        raise state.GateError(
            f"This screen's recorded settings (5_screen/screen_settings.json) lack {', '.join(missing)}, "
            "so the settings it would run with are not on record. Start it over on record with "
            "restart-screen and a reason; nothing is deleted."
        )
    if not snap_path.is_file():
        _write_json(snap_path, snap)
        state.log(st, "screen_started", seed=snap["screening"]["seed"], procedure=snap["procedure"])
        state.save(folder, st)
    recs = load_records(folder)
    crit = (folder / "2_criteria.md").read_text(encoding="utf-8")
    done = {}
    for side in ("A", "B"):
        done[side] = screen.run_side(folder, side, recs, crit, snap["screeners"][side], snap["screening"], caller)
    raw_files = sorted(f"5_screen/raw/{p.name}" for p in (folder / "5_screen" / "raw").glob("*.txt"))
    files = [
        "5_screen/screen_settings.json",
        "5_screen/screen_A.jsonl",
        "5_screen/screen_B.jsonl",
        "5_screen/manifest.jsonl",
        *raw_files,
    ]
    _close(folder, st, "screen", files)
    return done


def restart_screen(folder: Path, reason: str) -> dict:
    """Start an unfinished screen over, both sides, on record. Returns what was set aside.

    For a screen that cannot finish (a batch refused every time) or that an earlier version of the
    tool started. The whole `5_screen/` folder moves to `superseded/<timestamp>/`, the reason goes
    into the review's log, and the next screen starts both sides from scratch with a new seed, so A
    and B are judged under the same procedure. Screeners may be changed before it runs.
    A finished screen is redone with `amend` instead.
    """
    if not reason.strip():
        raise ValueError("A restart needs a reason; it is written into the review's log.")
    st = state.load(folder)
    state.require_before(folder, st, "screen")
    src = folder / "5_screen"
    if not src.exists():
        raise StepError("No screen has started, so there is nothing to restart.")
    old = _read_json(src / "screen_settings.json") if (src / "screen_settings.json").is_file() else {}
    set_aside = {side: len(_read_jsonl(src / f"screen_{side}.jsonl")) for side in ("A", "B")}
    stamp = state.now().replace(":", "")
    dst = folder / "superseded" / stamp / "5_screen"
    if dst.exists():
        raise StepError("Another change was recorded this same second; run the restart again.")
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(dst))
    state.log(
        st,
        "screen_restarted",
        reason=reason.strip(),
        moved_to=f"superseded/{stamp}/5_screen",
        verdicts_set_aside=set_aside,
        previous_seed=old.get("screening", {}).get("seed"),
        previous_procedure=old.get("procedure", "tool 0.2.0 or earlier"),
    )
    state.save(folder, st)
    return {"moved_to": f"superseded/{stamp}/5_screen", "verdicts_set_aside": set_aside}


# ------------------------------------------------------------------------------------ step 6


def run_check(folder: Path) -> dict:
    """Step 6: agreement, quotes, known papers. Always closes, as a record; a FAIL blocks deciding."""
    st = state.load(folder)
    state.require_before(folder, st, "check")
    recs = load_records(folder)
    verdicts = {s: screen.load_verdicts(folder, s) for s in ("A", "B")}
    known = _read_json(folder / "3_known_papers.json")
    hits = _read_json(folder / "4_search" / "known_papers_found.json")
    chars = _read_json(folder / "5_screen" / "screen_settings.json")["screening"]["abstract_chars"]
    report = check.run_check(recs, verdicts, known, hits, chars)
    _write_json(folder / "6_check.json", report)
    _close(folder, st, "check", ["6_check.json"], result=report["result"])
    return report


# ------------------------------------------------------------------------------------ steps 7 and 8


SHEET_HEADER = [
    "ID",
    "Title",
    "First author",
    "Year",
    "Journal",
    "DOI",
    "Screener A",
    "Quote A",
    "Screener B",
    "Quote B",
    "Agreement",
    "Quote check",
    "DECISION",
    "REASON",
    "DECIDED ON",
]
SHEET_WIDTHS = [8, 50, 18, 6, 25, 22, 10, 45, 10, 45, 12, 30, 14, 40, 20]


def _context(folder: Path) -> dict:
    st = state.load(folder)
    snap = _read_json(folder / "5_screen" / "screen_settings.json")
    check_report = _read_json(folder / "6_check.json")
    queries = _read_jsonl(folder / "4_search" / "queries.jsonl")
    manifest = _read_jsonl(folder / "5_screen" / "manifest.jsonl")
    cfg = settings(folder)
    run_record = {
        "review": st["review_id"],
        "tool_version": st["tool_version"],
        "rules_version": st["rules_version"],
        "created_at": st["created_at"],
        "steps_closed": {
            k: {"at": v["closed_at"], "tool_version": v.get("tool_version"), "rules_version": v.get("rules_version")}
            for k, v in st["steps"].items()
        },
        "query_versions": queries,
        "screening_procedure": snap.get("procedure"),
        "screeners": snap["screeners"],
        "screening": snap["screening"],
        "chosen_by": snap.get("chosen_by", {}),
        "model_calls": len(manifest),
        "refused_replies": sum(1 for m in manifest if not m.get("ok")),
        "tokens_in": sum(m.get("tokens_in") or 0 for m in manifest),
        "tokens_out": sum(m.get("tokens_out") or 0 for m in manifest),
        "prompt_sha256_per_batch": sorted({m["prompt_sha256"] for m in manifest})[:3] + (["..."] if len(manifest) > 3 else []),
        "screen_restarts": [
            {k: e.get(k) for k in ("at", "reason", "moved_to", "verdicts_set_aside")}
            for e in st["log"]
            if e["event"] == "screen_restarted"
        ],
    }
    caveats = [
        "The AI screeners are not validated: their answers are proposals for the researcher, not decisions.",
        "Only titles and abstracts were read; a paper whose abstract does not show the criteria may be missed.",
        *check_report["caveats"],
    ]
    if st["steps"].get("check", {}).get("result") == "FAIL":
        caveats.insert(0, "The check FAILED: the review stops here until the failure is fixed with amend.")
    cfg_counts = _read_json(folder / "4_search" / "count.json")
    return {
        "review_id": st["review_id"],
        "language": cfg["language"],
        "question": _read_json(folder / "1_question.json"),
        "criteria": (folder / "2_criteria.md").read_text(encoding="utf-8"),
        "known": _read_json(folder / "3_known_papers.json"),
        "hits": _read_json(folder / "4_search" / "known_papers_found.json"),
        "query": (folder / "4_search" / "query.txt").read_text(encoding="utf-8").strip(),
        "query_versions": len(queries),
        # What each source received, as recorded at the time; a review searched before this was
        # recorded shows nothing rather than a reconstruction.
        "sent": {search.SOURCES[s]: q for s, q in (queries[-1].get("sent") or {}).items()} if queries else {},
        "sources_searched": [search.SOURCES[s] for s in _read_json(folder / "4_search" / "search_settings.json")["sources"]],
        "sources_not_searched": _not_searched(_read_json(folder / "4_search" / "search_settings.json")["sources"]),
        "counts": cfg_counts,
        "settings": snap,
        "chosen_by": snap.get("chosen_by", {}),
        "records": load_records(folder),
        "verdicts": {s: screen.load_verdicts(folder, s) for s in ("A", "B")},
        "check": check_report,
        "caveats": caveats,
        "decisions": current_decisions(folder),
        "run_record": json.dumps(run_record, indent=2, ensure_ascii=False),
    }


def _not_searched(used: list[str]) -> str:
    skipped = [name for key, name in search.SOURCES.items() if key not in used]
    return (", ".join(skipped) + " (left out by the researcher); " if skipped else "") + SOURCES_NOT_SEARCHED


def _sheet_rows(ctx: dict) -> list[list[object]]:
    inc = {s: {r for r, v in ctx["verdicts"][s].items() if v["include"]} for s in ("A", "B")}
    flags: dict[str, list[str]] = {}
    for f in ctx["check"].get("flagged", []):
        flags.setdefault(f["rid"], []).append(f"{f['side']}: quote not found, answer set aside")
    rows = []
    for r in ctx["records"]:
        rid = r["rid"]
        g = page.group_of(rid, inc["A"], inc["B"])
        if g == "none":
            continue  # the sheet lists candidates; every record stays on the page
        va, vb = ctx["verdicts"]["A"][rid], ctx["verdicts"]["B"][rid]
        d = ctx["decisions"].get(rid, {})
        rows.append(
            [
                rid,
                r["title"],
                r.get("first_author"),
                r.get("year"),
                r.get("journal"),
                r.get("doi"),
                "include" if va["include"] else "exclude",
                va["quote"],
                "include" if vb["include"] else "exclude",
                vb["quote"],
                "both include" if g == "both" else "DISAGREE",
                "; ".join(flags.get(rid, [])) or "ok",
                d.get("decision", ""),
                d.get("reason", ""),
                d.get("decided_at", ""),
            ]
        )
    rows.sort(key=lambda row: (row[11] == "ok", row[10] != "DISAGREE", row[0]))
    return rows


def present(folder: Path) -> dict:
    """Step 7: the results page and the decision sheet, as of the check (no decisions yet)."""
    st = state.load(folder)
    state.require_before(folder, st, "present")
    ctx = _context(folder)
    (folder / "7_results.html").write_text(page.render(ctx), encoding="utf-8")
    xlsx.write(folder / "7_decision_sheet.xlsx", SHEET_HEADER, _sheet_rows(ctx), SHEET_WIDTHS)
    _close(folder, st, "present", ["7_results.html", "7_decision_sheet.xlsx"])
    return {"candidates": len(_sheet_rows(ctx)), "records": len(ctx["records"])}


def current_decisions(folder: Path) -> dict[str, dict]:
    """rid -> latest decision. The decision log is append-only; later entries win.

    A decision names its paper, so after an amend renumbers the records it follows that paper to its
    new id; a decision whose paper is no longer among the records stays in the log but is not
    current. Decisions recorded before papers were named are taken at their id, as they were.
    """
    rid_of = {records.paper_key(r): r["rid"] for r in load_records(folder)}
    out: dict[str, dict] = {}
    for row in _read_jsonl(folder / "8_decisions.jsonl"):
        rid = rid_of.get(row["paper"]) if "paper" in row else row["rid"]
        if rid:
            out[rid] = dict(row, rid=rid)
    return out


def _require_check_passed(folder: Path, st: dict) -> None:
    state.require_before(folder, st, "decide")
    if st["steps"]["check"].get("result") != "PASS":
        report = _read_json(folder / "6_check.json")
        raise state.GateError(
            "The check failed, so no decision can be recorded until it is fixed with amend. "
            "Failures: " + " ".join(report["failures"][:3])
        )


def decide(folder: Path, rid: str, decision: str, reason: str, via: str = "chat") -> dict:
    """Step 8: record one decision with its reason, then refresh the decided page and sheet."""
    st = state.load(folder)
    _require_check_passed(folder, st)
    by_rid = {r["rid"]: r for r in load_records(folder)}
    if rid not in by_rid:
        raise StepError(f"There is no record {rid} in this review.")
    if decision not in DECISIONS:
        raise StepError(f"Decision must be one of: {', '.join(DECISIONS)}.")
    if not reason.strip():
        raise StepError("Every decision needs a reason, in the researcher's words.")
    row = {
        "rid": rid,
        "paper": records.paper_key(by_rid[rid]),
        "decision": decision,
        "reason": reason.strip(),
        "decided_at": state.now(),
        "via": via,
    }
    _append_jsonl(folder / "8_decisions.jsonl", row)
    state.log(st, "decision", rid=rid, decision=decision, via=via)
    state.save(folder, st)
    refresh_decided(folder)
    return row


def import_sheet(folder: Path, sheet_path: Path) -> list[dict]:
    """Step 8 from a filled decision sheet. A blank cell never erases an earlier decision."""
    st = state.load(folder)
    _require_check_passed(folder, st)
    rows = xlsx.read(sheet_path)
    if not rows or rows[0][: len(SHEET_HEADER)] != SHEET_HEADER:
        raise StepError("This file is not this tool's decision sheet (its header row differs).")
    col = {name: i for i, name in enumerate(SHEET_HEADER)}
    title_of = {r["rid"]: records.norm_title(r["title"]) for r in load_records(folder)}
    filled = []
    for row in rows[1:]:
        row = row + [""] * (len(SHEET_HEADER) - len(row))
        rid, decision, reason = row[col["ID"]].strip(), row[col["DECISION"]].strip().lower(), row[col["REASON"]].strip()
        if not decision:
            continue
        if rid not in title_of:
            raise StepError(f"The sheet has a row {rid!r} that is not a record of this review. Nothing from it was recorded.")
        if decision not in DECISIONS or not reason:
            raise StepError(
                f"Row {rid}: a decision must be one of {', '.join(DECISIONS)}, with a reason. Nothing from the sheet was recorded."
            )
        if title_of[rid] != records.norm_title(row[col["Title"]]):
            raise StepError(
                f"This sheet was made before the records changed: {rid} is now a different paper. "
                "Nothing from it was recorded. Fill in the current decision sheet instead."
            )
        filled.append((rid, decision, reason))
    existing = current_decisions(folder)
    recorded = []
    for rid, decision, reason in filled:
        prev = existing.get(rid)
        if prev and prev["decision"] == decision and prev["reason"] == reason:
            continue
        recorded.append(decide(folder, rid, decision, reason, via="sheet"))
    return recorded


def refresh_decided(folder: Path) -> None:
    """Rewrite the page and sheet with the decisions so far. These two files are never locked."""
    ctx = _context(folder)
    (folder / "8_results_with_decisions.html").write_text(page.render(ctx), encoding="utf-8")
    xlsx.write(folder / "8_decision_sheet.xlsx", SHEET_HEADER, _sheet_rows(ctx), SHEET_WIDTHS)


# ------------------------------------------------------------------------------------ status


def status(folder: Path) -> dict:
    """Where the review stands and what comes next, read from the record."""
    st = state.load(folder)
    steps = {s: ("done" if state.is_closed(st, s) else "open") for s in state.STEPS}
    nxt = next((s for s in state.STEPS if steps[s] == "open"), "decide")
    out = {
        "review": st["review_id"],
        "folder": str(folder),
        "steps": steps,
        "next": state.STEP_LABELS[nxt],
        "tool_version": TOOL_VERSION,
        "rules_version": st["rules_version"],
    }
    for earlier in state.STEPS:
        if not state.is_closed(st, earlier):
            break
        try:
            state.verify_closed(folder, st, earlier)
        except state.GateError as e:
            out["problem"] = str(e)
            break
    if state.is_closed(st, "check"):
        out["check"] = st["steps"]["check"]["result"]
    if state.is_closed(st, "present"):
        cands = {r[0] for r in _sheet_rows(_context(folder))}
        decided = {rid for rid, d in current_decisions(folder).items() if d["decision"] != "undecided"}
        out["decisions"] = f"{len(cands & decided)} of {len(cands)} candidates decided"
    return out
