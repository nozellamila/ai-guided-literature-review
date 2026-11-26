"""The check step: agreement, quotes, and the known papers. A failure stops the review.

What makes the check fail:
- an included record whose quote is missing or is not in the abstract the screener was shown;
- a must-find paper that neither screener included (it would never reach the researcher);
- a must-exclude paper that a screener included (the screener did not apply the criteria).

What does not make it fail, and is reported instead:
- low agreement between A and B. No pass mark is invented for it; every disagreement goes to the
  researcher, who decides.
- a must-exclude paper the search did not retrieve: then the screeners were never tested on it,
  and the page says so.
"""

from __future__ import annotations

from .quotes import quote_ok
from .screen import shown_text


def kappa(a_pos: set, b_pos: set, universe: set) -> float | None:
    """Cohen's kappa: agreement between A and B corrected for agreement expected by chance.

    1 is perfect agreement, 0 is what chance alone would give. None when it is undefined (no
    records, or both screeners gave every record the same answer).
    """
    n = len(universe)
    if not n:
        return None
    both = len(a_pos & b_pos)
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
    failures, caveats, quote_rows = [], [], []

    for side in ("A", "B"):
        for rid in sorted(inc[side]):
            v = verdicts[side][rid]
            ok = quote_ok(v["quote"], shown_text(by_rid[rid], abstract_chars))
            quote_rows.append({"side": side, "rid": rid, "quote_ok": ok})
            if ok is not True:
                why = "gave no quote" if ok is None else "quoted words that are not in the abstract"
                failures.append(f"Screener {side} included {rid} but {why}.")

    for doi, rid in hits["must_find"].items():
        if rid is None:
            failures.append(f"Must-find paper {doi} was not retrieved by the search.")
        elif rid not in inc["A"] | inc["B"]:
            failures.append(f"Must-find paper {doi} ({rid}) was excluded by both screeners.")
        elif rid not in inc["A"] & inc["B"]:
            caveats.append(f"Must-find paper {doi} ({rid}) was included by only one screener.")
    for doi, rid in hits["must_exclude"].items():
        if rid is None:
            caveats.append(f"Must-exclude paper {doi} was not retrieved, so the screeners were not tested on it.")
        elif rid in inc["A"] | inc["B"]:
            failures.append(f"Must-exclude paper {doi} ({rid}) was included by a screener.")

    agree = sum(1 for rid in universe if (rid in inc["A"]) == (rid in inc["B"]))
    k = kappa(inc["A"], inc["B"], universe)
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
        "raw_agreement": round(agree / len(universe), 4) if universe else None,
        "kappa": round(k, 4) if k is not None else None,
        "quotes": quote_rows,
        "nothing_found": not (inc["A"] | inc["B"]),
    }
