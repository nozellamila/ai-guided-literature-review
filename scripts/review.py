"""AI-guided literature review: one command per step.

    python scripts/review.py new <review-id> [--language en|pt]
    python scripts/review.py status [<review-id>]
    python scripts/review.py question <review-id> --purpose scope|claim --text "..."
    python scripts/review.py criteria <review-id> --include "..." [--include ...] [--exclude ...] --against "..."
    python scripts/review.py known <review-id> --must-find DOI [--must-find DOI] [--must-exclude DOI]
    python scripts/review.py search <review-id> --query "..."
    python scripts/review.py screen <review-id>
    python scripts/review.py restart-screen <review-id> --reason "..."
    python scripts/review.py check <review-id>
    python scripts/review.py present <review-id>
    python scripts/review.py decide <review-id> <record-id> adopt|discard|read-full-text|undecided --reason "..."
    python scripts/review.py import-sheet <review-id> <filled-sheet.xlsx>
    python scripts/review.py amend <review-id> <step> --reason "..."
    python scripts/review.py set-screener <review-id> A|B --model M [--base-url URL] [--key-name NAME]
    python scripts/review.py set-limit <review-id> N
    python scripts/review.py set-sources <review-id> openalex [europepmc]

Every step refuses to run before the previous one is finished, and refuses to run if anything
agreed in an earlier step was changed. Messages are printed in plain words; the exit code is 0
when the step did what it was asked, 1 when it stopped and said why.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lit_review import net, search, state, steps  # noqa: E402
from lit_review.screen import ScreenError  # noqa: E402


def _folder(review_id: str) -> Path:
    return state.review_dir(review_id)


def _print(obj: object) -> None:
    print(json.dumps(obj, indent=2, ensure_ascii=False) if not isinstance(obj, str) else obj)


def cmd_status(a: argparse.Namespace) -> None:
    if a.review_id:
        _print(steps.status(_folder(a.review_id)))
        return
    home = state.reviews_home()
    found = sorted(p.parent.name for p in home.glob("*/state.json")) if home.is_dir() else []
    _print({"reviews_folder": str(home), "reviews": found or "none yet: start one with 'new'"})


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="review.py", description="AI-guided literature review, one step at a time.")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("new", help="start a review")
    s.add_argument("review_id")
    s.add_argument("--language", default="en", choices=["en", "pt"])
    s.set_defaults(fn=lambda a: (steps.new(_folder(a.review_id), a.language), _print(steps.status(_folder(a.review_id))))[-1])

    s = sub.add_parser("status", help="where a review stands and what comes next")
    s.add_argument("review_id", nargs="?")
    s.set_defaults(fn=cmd_status)

    s = sub.add_parser("question", help="step 1")
    s.add_argument("review_id")
    s.add_argument("--text", required=True)
    s.add_argument("--purpose", required=True, choices=["scope", "claim"])
    s.set_defaults(
        fn=lambda a: (steps.question(_folder(a.review_id), a.text, a.purpose), _print("Step 1 finished: question recorded."))[-1]
    )

    s = sub.add_parser("criteria", help="step 2")
    s.add_argument("review_id")
    s.add_argument("--include", action="append", default=[])
    s.add_argument("--exclude", action="append", default=[])
    s.add_argument("--against", action="append", default=[])
    s.set_defaults(
        fn=lambda a: (
            steps.criteria(_folder(a.review_id), a.include, a.exclude, a.against),
            _print("Step 2 finished: criteria locked."),
        )[-1]
    )

    s = sub.add_parser("known", help="step 3")
    s.add_argument("review_id")
    s.add_argument("--must-find", action="append", default=[])
    s.add_argument("--must-exclude", action="append", default=[])
    s.set_defaults(
        fn=lambda a: _print({"step 3 finished": steps.known_papers(_folder(a.review_id), a.must_find, a.must_exclude)})
    )

    s = sub.add_parser("search", help="step 4")
    s.add_argument("review_id")
    s.add_argument("--query", required=True)
    s.set_defaults(fn=cmd_search)

    s = sub.add_parser("screen", help="step 5")
    s.add_argument("review_id")
    s.set_defaults(fn=lambda a: _print({"step 5 finished, records screened now": steps.run_screen(_folder(a.review_id))}))

    s = sub.add_parser("restart-screen", help="start an unfinished screen over, both sides (recorded, with a reason)")
    s.add_argument("review_id")
    s.add_argument("--reason", required=True)
    s.set_defaults(fn=lambda a: _print({"screen restarted": steps.restart_screen(_folder(a.review_id), a.reason)}))

    s = sub.add_parser("check", help="step 6")
    s.add_argument("review_id")
    s.set_defaults(fn=cmd_check)

    s = sub.add_parser("present", help="step 7")
    s.add_argument("review_id")
    s.set_defaults(
        fn=lambda a: _print(
            {
                "step 7 finished": steps.present(_folder(a.review_id)),
                "page": str(_folder(a.review_id) / "7_results.html"),
                "sheet": str(_folder(a.review_id) / "7_decision_sheet.xlsx"),
            }
        )
    )

    s = sub.add_parser("decide", help="step 8: one decision")
    s.add_argument("review_id")
    s.add_argument("record_id")
    s.add_argument("decision", choices=steps.DECISIONS)
    s.add_argument("--reason", required=True)
    s.add_argument("--via", default="chat", choices=["chat", "command line"])
    s.set_defaults(
        fn=lambda a: _print({"recorded": steps.decide(_folder(a.review_id), a.record_id, a.decision, a.reason, a.via)})
    )

    s = sub.add_parser("import-sheet", help="step 8: decisions from a filled sheet")
    s.add_argument("review_id")
    s.add_argument("sheet")
    s.set_defaults(fn=lambda a: _print({"recorded": steps.import_sheet(_folder(a.review_id), Path(a.sheet))}))

    s = sub.add_parser("amend", help="redo a finished step (recorded, with a reason)")
    s.add_argument("review_id")
    s.add_argument("step", choices=state.STEPS)
    s.add_argument("--reason", required=True)
    s.set_defaults(
        fn=lambda a: _print({"reopened": state.amend(_folder(a.review_id), state.load(_folder(a.review_id)), a.step, a.reason)})
    )

    s = sub.add_parser("set-screener", help="choose a screener's model before screening")
    s.add_argument("review_id")
    s.add_argument("side", choices=["A", "B"])
    s.add_argument("--model", required=True)
    s.add_argument("--base-url")
    s.add_argument("--key-name")
    s.set_defaults(
        fn=lambda a: (
            steps.set_screener(_folder(a.review_id), a.side, a.model, a.base_url, a.key_name),
            _print(f"Screener {a.side} set to {a.model}."),
        )[-1]
    )

    s = sub.add_parser("set-sources", help="which sources the search uses (before the search)")
    s.add_argument("review_id")
    s.add_argument("sources", nargs="+", choices=list(search.SOURCES))
    s.set_defaults(
        fn=lambda a: (steps.set_sources(_folder(a.review_id), a.sources), _print(f"Search sources: {', '.join(a.sources)}."))[-1]
    )

    s = sub.add_parser("set-limit", help="most records a search may return before it stops")
    s.add_argument("review_id")
    s.add_argument("limit", type=int)
    s.set_defaults(
        fn=lambda a: (steps.set_search_limit(_folder(a.review_id), a.limit), _print(f"Search limit set to {a.limit}."))[-1]
    )
    return p


def cmd_search(a: argparse.Namespace) -> None:
    r = steps.run_search(_folder(a.review_id), a.query)
    if r["closed"]:
        _print({"step 4 finished": {k: r[k] for k in ("sources", "retrieved", "dropped_toc", "merged")}})
    else:
        _print(
            {
                "step 4 NOT finished": "the search did not retrieve every must-find paper",
                "missing must-find": r["missing"],
                "counts": r["sources"],
                "next": "revise the query and run the search again; every attempt is recorded",
            }
        )


def cmd_check(a: argparse.Namespace) -> None:
    r = steps.run_check(_folder(a.review_id))
    _print(
        {
            k: r[k]
            for k in (
                "result",
                "failures",
                "caveats",
                "n_records",
                "included_A",
                "included_B",
                "included_both",
                "raw_agreement",
                "kappa",
            )
        }
    )


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        args.fn(args)
    except (
        state.GateError,
        steps.StepError,
        ScreenError,
        search.TooManyRecords,
        net.HttpError,
        FileNotFoundError,
        FileExistsError,
        ValueError,
    ) as e:
        print(f"STOPPED: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
