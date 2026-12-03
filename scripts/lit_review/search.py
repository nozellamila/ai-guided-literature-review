"""Searching OpenAlex and Europe PMC with one saved query, and checking the known papers.

The query is run exactly as saved on every source, in titles and abstracts only: the screeners read
only titles and abstracts, so a record that matched only in a full text could not be judged on what
matched. `sent_query` gives the exact text each source receives, and the review records it. A search that returns more records
than the review's limit stops and says so; it is never cut short silently, because a cut-off list
looks complete and is not.
"""

from __future__ import annotations

import urllib.parse

from . import net
from .records import clean_doi

OPENALEX = "https://api.openalex.org/works"
EUROPEPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
SOURCES = {"openalex": "OpenAlex", "europepmc": "Europe PMC"}


class TooManyRecords(Exception):
    """The query matches more records than the review allows; narrow it or raise the limit."""


def abstract_from_inverted_index(index: dict | None) -> str:
    """OpenAlex stores abstracts as word -> positions; rebuild the text."""
    if not index:
        return ""
    words: dict[int, str] = {}
    for word, positions in index.items():
        for p in positions:
            words[p] = word
    return " ".join(words[i] for i in sorted(words))


def sent_query(source: str, query: str) -> str:
    """The saved query exactly as it is sent to `source`, limited to titles and abstracts."""
    if source == "openalex":
        return f"title_and_abstract.search:{query}"
    if source == "europepmc":
        return f"TITLE_ABS:({query})"
    raise ValueError(f"Unknown source {source!r}.")


def openalex_count(query: str) -> int:
    """How many works match `query` in title and abstract."""
    data, _ = net.request_json(_openalex_url(query, per_page=1, cursor=None), bearer=net.read_key("OPENALEX_API_KEY"))
    return int(data["meta"]["count"])


def _openalex_url(query: str, per_page: int, cursor: str | None) -> str:
    params = {
        "filter": sent_query("openalex", query),
        "per-page": str(per_page),
        "select": "id,doi,title,publication_year,primary_location,abstract_inverted_index,authorships,type,is_retracted",
    }
    if cursor:
        params["cursor"] = cursor
    return OPENALEX + "?" + urllib.parse.urlencode(params)


def search_openalex(query: str, limit: int) -> list[dict]:
    """All works matching `query` in title and abstract. Raises `TooManyRecords` above `limit`."""
    key = net.read_key("OPENALEX_API_KEY")
    count = openalex_count(query)
    if count > limit:
        raise TooManyRecords(f"OpenAlex: {count} records match, above the limit of {limit}.")
    out, cursor = [], "*"
    while cursor:
        data, _ = net.request_json(_openalex_url(query, per_page=200, cursor=cursor), bearer=key)
        for w in data.get("results", []):
            loc = w.get("primary_location") or {}
            src = loc.get("source") or {}
            authors = w.get("authorships") or []
            out.append(
                {
                    "source": "openalex",
                    "source_id": w.get("id", ""),
                    "doi": clean_doi(w.get("doi")),
                    "title": w.get("title") or "",
                    "year": w.get("publication_year"),
                    "journal": src.get("display_name") or "",
                    "first_author": (authors[0].get("author") or {}).get("display_name", "") if authors else "",
                    "abstract": abstract_from_inverted_index(w.get("abstract_inverted_index")),
                    "type": w.get("type") or "",
                    "retracted": bool(w.get("is_retracted")),
                }
            )
        cursor = data.get("meta", {}).get("next_cursor") if data.get("results") else None
    return out


def _europepmc_params(query: str, page_size: int, result_type: str, cursor: str | None = None) -> dict:
    params = {"query": sent_query("europepmc", query), "format": "json", "pageSize": str(page_size), "resultType": result_type}
    if cursor:
        params["cursorMark"] = cursor
    return params


def europepmc_count(query: str) -> int:
    """How many records match `query` in title and abstract in Europe PMC."""
    data, _ = net.request_json(EUROPEPMC + "?" + urllib.parse.urlencode(_europepmc_params(query, 1, "lite")))
    return int(data.get("hitCount", 0))


def search_europepmc(query: str, limit: int) -> list[dict]:
    """All Europe PMC records matching `query` in title and abstract. Raises `TooManyRecords` above `limit`."""
    count = europepmc_count(query)
    if count > limit:
        raise TooManyRecords(f"Europe PMC: {count} records match, above the limit of {limit}.")
    # Pages of 100: a page of 1,000 full records timed out when measured, 100 and 500 did not.
    out, cursor = [], "*"
    while True:
        params = _europepmc_params(query, 100, "core", cursor)
        data, _ = net.request_json(EUROPEPMC + "?" + urllib.parse.urlencode(params))
        results = data.get("resultList", {}).get("result", [])
        for r in results:
            journal = ((r.get("journalInfo") or {}).get("journal") or {}).get("title", "")
            out.append(
                {
                    "source": "europepmc",
                    "source_id": f"{r.get('source', '')}:{r.get('id', '')}",
                    "doi": clean_doi(r.get("doi")),
                    "title": r.get("title") or "",
                    "year": int(r["pubYear"]) if str(r.get("pubYear", "")).isdigit() else None,
                    "journal": journal or r.get("bookOrReportDetails", {}).get("publisher", ""),
                    "first_author": (r.get("authorString") or "").split(",")[0].strip(),
                    "abstract": r.get("abstractText") or "",
                    "type": ",".join((r.get("pubTypeList") or {}).get("pubType", []))
                    if isinstance((r.get("pubTypeList") or {}).get("pubType"), list)
                    else "",
                    "retracted": False,
                }
            )
        nxt = data.get("nextCursorMark")
        if not results or not nxt or nxt == cursor:
            break
        cursor = nxt
    return out


def lookup_doi(doi: str) -> dict | None:
    """Title, year and journal of one DOI from OpenAlex, or None if OpenAlex does not know it."""
    url = f"{OPENALEX}/doi:{urllib.parse.quote(doi)}?select=doi,title,publication_year,primary_location"
    try:
        data, _ = net.request_json(url, bearer=net.read_key("OPENALEX_API_KEY"))
    except net.HttpError as e:
        if e.status == 404:
            return None
        raise
    src = ((data.get("primary_location") or {}).get("source") or {}).get("display_name", "")
    return {
        "doi": clean_doi(data.get("doi")) or doi,
        "title": data.get("title") or "",
        "year": data.get("publication_year"),
        "journal": src,
    }


def known_paper_hits(records: list[dict], known: dict) -> dict:
    """For each known paper, the record id it was retrieved as, or None if the search missed it."""
    by_doi = {r["doi"]: r["rid"] for r in records if r.get("doi")}
    return {role: {p["doi"]: by_doi.get(p["doi"]) for p in known.get(role, [])} for role in ("must_find", "must_exclude")}
