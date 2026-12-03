"""The check step: agreement, quotes, and the known papers. A failure stops the review.

An inclusion whose quote is missing or is not in the abstract the screener was shown is set aside:
that one answer no longer counts as an inclusion, the record is flagged, and it still goes to the
researcher, who reads it and decides. The rest of the review stands. (A cheap screener misquotes
now and then; failing a whole review for one bad answer would make the tool unusable, while
letting the answer count would let an unsupported inclusion through.)

What makes the check fail:
- a must-find paper that no screener included with a real quote (the screeners did not find it);
- a must-exclude paper that a screener included (the screener did not apply the criteria).

What does not make it fail, and is reported instead:
- low agreement between A and B. No pass mark is invented for it; every disagreement goes to the
  researcher, who decides.
- a must-exclude paper the search did not retrieve: then the screeners were never tested on it,
  and the page says so.
"""

from __future__ import annotations

from .quotes import MIN_WORDS, quote_ok, too_short
from .screen import shown_text


def kappa(a_pos: set, b_pos: set, universe: set) -> float | None:
    """Cohen's kappa: agreement between A and B corrected for agreement expected by chance.

    1 is perfect agreement, 0 is what chance alone would give. None when it is undefined (no
    records, or both screeners gave every record the same answer).
    """
    n = len(universe)
    if not n:
        return None
    both = len(a_pos & b_pos & universe)
    neither = len(universe - a_pos - b_pos)
    po = (both + neither) / n
    pa, pb = len(a_pos & universe) / n, len(b_pos & universe) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return (po - pe) / (1 - pe) if pe != 1 else None


def run_check(records: list[dict], verdicts: dict[str, dict[str, dict]], known: dict, hits: dict, abstract_chars: int) -> dict:
    """Run every check. Returns the report written to `6_check.json`."""
    universe = {r["rid"] for r in records}
    by_rid = {r["rid"]: r for r in records}
    inc = {side: {rid for rid, v in verdicts[side].items() if v["include"]} for side in ("A", "B")}
    failures, caveats, quote_rows, flagged = [], [], [], []

    for side in ("A", "B"):
        for rid in sorted(inc[side]):
            v = verdicts[side][rid]
            ok = quote_ok(v["quote"], shown_text(by_rid[rid], abstract_chars))
            quote_rows.append({"side": side, "rid": rid, "quote_ok": ok})
            if ok is not True:
                if ok is None:
                    why = "gave no quote"
                elif too_short(v["quote"]):
                    why = f"gave a quote with a part shorter than {MIN_WORDS} words"
                else:
                    why = "quoted words that are not in the abstract"
                flagged.append({"side": side, "rid": rid, "why": why})
    set_aside = {(f["side"], f["rid"]) for f in flagged}
    # Inclusions that stand: the ones whose quote was found in the abstract.
    valid = {side: {rid for rid in inc[side] if (side, rid) not in set_aside} for side in ("A", "B")}
    if flagged:
        caveats.append(
            f"{len(flagged)} inclusion(s) set aside because the quote was not in the abstract: "
            + "; ".join(f"screener {f['side']} on {f['rid']} {f['why']}" for f in flagged)
            + ". These records are flagged for you to read and decide."
        )

    for doi, rid in hits["must_find"].items():
        if rid is None:
            failures.append(f"Must-find paper {doi} was not retrieved by the search.")
        elif rid not in inc["A"] | inc["B"]:
            failures.append(f"Must-find paper {doi} ({rid}) was excluded by both screeners.")
        elif rid not in valid["A"] | valid["B"]:
            failures.append(f"Must-find paper {doi} ({rid}) was included, but never with a real quote from its abstract.")
        elif rid not in valid["A"] & valid["B"]:
            caveats.append(f"Must-find paper {doi} ({rid}) was included by only one screener.")
    for doi, rid in hits["must_exclude"].items():
        if rid is None:
            caveats.append(f"Must-exclude paper {doi} was not retrieved, so the screeners were not tested on it.")
        elif rid in inc["A"] | inc["B"]:
            failures.append(f"Must-exclude paper {doi} ({rid}) was included by a screener.")

    # Agreement compares answers that stand, so a record with a set-aside answer is left out of it.
    compared = universe - {rid for _, rid in set_aside}
    agree = sum(1 for rid in compared if (rid in inc["A"]) == (rid in inc["B"]))
    k = kappa(inc["A"], inc["B"], compared)
    if k is None:
        caveats.append("Agreement beyond chance (kappa) is undefined for these answers.")
    return {
        "result": "FAIL" if failures else "PASS",
        "failures": failures,
        "caveats": caveats,
        "n_records": len(universe),
        "included_A": len(inc["A"]),
        "included_B": len(inc["B"]),
        "included_both": len(inc["A"] & inc["B"]),
        "included_either": len(inc["A"] | inc["B"]),
        "n_compared": len(compared),
        "raw_agreement": round(agree / len(compared), 4) if compared else None,
        "kappa": round(k, 4) if k is not None else None,
        "quotes": quote_rows,
        "flagged": flagged,
        "nothing_found": not (inc["A"] | inc["B"]),
    }
