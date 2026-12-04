"""Bibliographic records: normalising titles and DOIs, merging duplicates, dropping non-papers.

Two exports of one paper must reduce to the same title key. Measured on real searches: one source
writes `<sup>18</sup>F` where another writes `¹⁸F`, and some prefix `RETRACTED:`. So the key
unescapes entities, strips tags, folds Unicode and drops a retraction prefix before reducing to
letters and digits.

A DOI alone is never a merge key: one supplement DOI has been seen covering 61 unrelated
abstracts. Two records are one paper when they share a DOI that no other title uses, or share a
title key while their DOIs do not conflict.
"""

from __future__ import annotations

import html
import re
import unicodedata
from collections import defaultdict

TAG_STRIP_RE = re.compile(r"<[^>]+>")
RETRACTED_RE = re.compile(r"^\s*(retracted(\s+article)?|retraction)\s*:\s*", re.I)
# A conference volume indexed as if it were a paper, its abstract the volume's table of contents.
# It matches a topic search because the list of titles contains the search words, not because the
# volume is about the topic, and it would count once while standing for hundreds of papers.
PROCEEDINGS_TOC_RE = re.compile(r"^\s*the\s+proceedings\s+contain\s+\d+\s+papers?\b", re.I)
DOI_RE = re.compile(r"10\.\d{4,9}/\S+")


def clean_doi(value: str | None) -> str:
    """A bare lowercase DOI (`10.xxxx/...`), or '' when none can be found."""
    s = (value or "").strip().lower()
    s = re.sub(r"^https?://(dx\.)?doi\.org/", "", s)
    s = s.replace("doi:", "").strip()
    m = DOI_RE.search(s)
    return m.group(0).rstrip(".") if m else ""


def norm_title(title: str | None) -> str:
    """The merge key: letters and digits only, after markup, entities and accents are removed."""
    t = html.unescape(title or "")
    t = TAG_STRIP_RE.sub(" ", t)
    t = RETRACTED_RE.sub("", t)
    t = unicodedata.normalize("NFKD", t).replace("×", "x")
    t = t.encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "", t.lower())


def is_proceedings_toc(abstract: str | None) -> bool:
    """True for a proceedings volume whose 'abstract' is its table of contents."""
    return bool(PROCEEDINGS_TOC_RE.match(abstract or ""))


def is_retracted(record: dict) -> bool:
    """True when the source flags the record as retracted or its title says so."""
    return bool(record.get("retracted")) or bool(RETRACTED_RE.match(record.get("title") or ""))


def merge(records: list[dict]) -> tuple[list[dict], list[dict]]:
    """Fold duplicates across sources. Returns (merged records, folds report).

    Each merged record keeps the first record's fields, fills empty ones from its duplicates, and
    lists every source it was found in, so the results page can say where each paper came from.
    """
    parent = list(range(len(records)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)

    titles_per_doi: dict[str, set[str]] = defaultdict(set)
    for r in records:
        if r.get("doi"):
            titles_per_doi[r["doi"]].add(norm_title(r.get("title")))
    by_doi: dict[str, list[int]] = defaultdict(list)
    by_title: dict[str, list[int]] = defaultdict(list)
    for i, r in enumerate(records):
        doi = r.get("doi") or ""
        # A DOI shared by three or more different titles is a container (a supplement or a
        # volume), not one paper, so it is not used to merge.
        if doi and len(titles_per_doi[doi]) < 3:
            by_doi[doi].append(i)
        key = norm_title(r.get("title"))
        if key:
            by_title[key].append(i)
    for idx in by_doi.values():
        for other in idx[1:]:
            union(idx[0], other)
    for idx in by_title.values():
        dois = {records[i].get("doi") for i in idx} - {"", None}
        if len(dois) > 1:
            continue  # same title, two different works
        for other in idx[1:]:
            union(idx[0], other)

    groups: dict[int, list[int]] = defaultdict(list)
    for i in range(len(records)):
        groups[find(i)].append(i)
    merged, folds = [], []
    for root in sorted(groups):
        members = groups[root]
        base = dict(records[members[0]])
        base["sources"] = sorted({records[i]["source"] for i in members})
        for i in members[1:]:
            for k, v in records[i].items():
                if v and not base.get(k):
                    base[k] = v
            folds.append({"kept": records[members[0]].get("source_id"), "folded": records[i].get("source_id")})
        merged.append(base)
    return merged, folds


def paper_key(record: dict) -> str:
    """Which paper a record is, across renumbering: its DOI, or its title key when it has none."""
    doi = (record.get("doi") or "").strip().lower()
    return f"doi:{doi}" if doi else f"title:{norm_title(record.get('title'))}"


def assign_ids(records: list[dict]) -> list[dict]:
    """Give each record a stable id `R0001...`, ordered by title key then DOI."""
    ordered = sorted(records, key=lambda r: (norm_title(r.get("title")), r.get("doi") or ""))
    for n, r in enumerate(ordered, start=1):
        r["rid"] = f"R{n:04d}"
    return ordered
