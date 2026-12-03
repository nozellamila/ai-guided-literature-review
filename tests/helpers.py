"""Local stand-ins for the network, so the real procedure runs end to end in tests.

Nothing is patched: the steps take their searchers, DOI lookup and model caller as parameters, and
these are ordinary functions with fixed, readable behaviour.
"""

from __future__ import annotations

import io
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from lit_review import steps  # noqa: E402

ANCHOR = "10.1000/anchor"
NEGATIVE = "10.1000/negative"

OPENALEX_RECORDS = [
    {
        "source": "openalex",
        "source_id": "W1",
        "doi": ANCHOR,
        "title": "Firing rate and recruitment threshold of motor units",
        "year": 2010,
        "journal": "J Neurophysiol",
        "first_author": "De Luca",
        "abstract": "We decomposed surface EMG signals. The firing rate decreased as the recruitment threshold increased in all muscles.",
    },
    {
        "source": "openalex",
        "source_id": "W2",
        "doi": NEGATIVE,
        "title": "Firing rate of cortical neurons in rats",
        "year": 2015,
        "journal": "J Neurosci",
        "first_author": "Smith",
        "abstract": "We recorded cortical neurons in rat brain slices in vitro.",
    },
    {
        "source": "openalex",
        "source_id": "W3",
        "doi": "10.1000/older",
        "title": "Motor unit recruitment in older adults",
        "year": 2018,
        "journal": "Exp Brain Res",
        "first_author": "Lee",
        "abstract": "In older adults the recruitment threshold was related to firing rate during ramp contractions.",
    },
    {
        "source": "openalex",
        "source_id": "W4",
        "doi": "",
        "title": "Proceedings of a meeting",
        "year": 2019,
        "journal": "",
        "first_author": "",
        "abstract": "The proceedings contain 120 papers. The topics include motor units and recruitment threshold.",
    },
]
EUROPEPMC_RECORDS = [
    {
        "source": "europepmc",
        "source_id": "MED:1",
        "doi": "",
        "title": "<i>Firing</i> rate and recruitment threshold of motor units",
        "year": 2010,
        "journal": "J Neurophysiol",
        "first_author": "De Luca CJ",
        "abstract": "We decomposed surface EMG signals. The firing rate decreased as the recruitment threshold increased in all muscles.",
    },
]


def searchers(openalex=None, europepmc=None) -> dict:
    """Searchers returning fixed records (copies, so a test cannot alter another's data)."""
    oa = OPENALEX_RECORDS if openalex is None else openalex
    ep = EUROPEPMC_RECORDS if europepmc is None else europepmc
    return {
        "openalex": lambda query, limit: [dict(r) for r in oa],
        "europepmc": lambda query, limit: [dict(r) for r in ep],
    }


def lookup(doi: str) -> dict | None:
    """DOI lookup that knows the two known papers and nothing else."""
    titles = {ANCHOR: "Firing rate and recruitment threshold of motor units", NEGATIVE: "Firing rate of cortical neurons in rats"}
    return {"doi": doi, "title": titles[doi], "year": 2010, "journal": "J"} if doi in titles else None


RECORD_RE = re.compile(r"### (R\d{4}) \(.*?\)\nTitle: (.*?)\nAbstract: (.*?)(?=\n\n### |\Z)", re.S)


def reply(verdicts: list[dict]) -> str:
    """A reply in the structured format the screening request asks for."""
    return json.dumps({"verdicts": verdicts}, ensure_ascii=False)


def scripted_caller(replies: list[str], calls: list | None = None):
    """A screener that returns the given raw replies in turn, then honest ones. Records each call."""
    honest = honest_caller()
    queue = list(replies)

    def call(screener: dict, prompt: str, reply_format: dict, max_reply_tokens: int) -> tuple[str, dict]:
        if calls is not None:
            calls.append(
                {"model": screener["model"], "prompt": prompt, "reply_format": reply_format, "max_reply_tokens": max_reply_tokens}
            )
        if queue:
            return queue.pop(0), {"finish_reason": "stop", "usage": {"prompt_tokens": 5, "completion_tokens": 5}}
        return honest(screener, prompt, reply_format, max_reply_tokens)

    return call


def honest_caller(prompts: list[str] | None = None):
    """A screener that includes motor-unit records and quotes the sentence that shows it."""

    def call(screener: dict, prompt: str, reply_format: dict, max_reply_tokens: int) -> tuple[str, dict]:
        if prompts is not None:
            prompts.append(prompt)
        records_part = prompt.split("## RECORDS", 1)[1]
        verdicts = []
        for rid, title, abstract in RECORD_RE.findall(records_part):
            sentence = next((s.strip() for s in re.split(r"(?<=\.)\s+", abstract) if "recruitment threshold" in s), "")
            include = "motor unit" in title.lower() and bool(sentence)
            verdicts.append({"rid": rid, "include": include, "quote": sentence if include else "", "reason": "test"})
        return reply(verdicts), {"finish_reason": "stop", "usage": {"prompt_tokens": 100, "completion_tokens": 20}}

    return call


class _Response(io.BytesIO):
    """What `urlopen` gives back: a readable JSON body, with headers."""

    def __init__(self, payload: dict):
        super().__init__(json.dumps(payload).encode())
        self.headers = {}


def local_model_service(sent: list):
    """An `urlopen` standing in for the screening service.

    It keeps every request exactly as the tool built it (URL, headers, body), so a test can see what
    would have left the computer, and answers like `honest_caller`.
    """
    honest = honest_caller()

    def urlopen(req, timeout=None):
        sent.append(req)
        body = json.loads(req.data)
        text, info = honest({"model": body["model"]}, body["messages"][0]["content"], body["response_format"], body["max_tokens"])
        return _Response(
            {"choices": [{"message": {"content": text}, "finish_reason": info["finish_reason"]}], "usage": info["usage"]}
        )

    return urlopen


def caller_from(rule):
    """A screener whose answer per record is `rule(rid, title, abstract, side_model) -> (include, quote)`."""

    def call(screener: dict, prompt: str, reply_format: dict, max_reply_tokens: int) -> tuple[str, dict]:
        verdicts = []
        for rid, title, abstract in RECORD_RE.findall(prompt.split("## RECORDS", 1)[1]):
            include, quote = rule(rid, title, abstract, screener["model"])
            verdicts.append({"rid": rid, "include": include, "quote": quote, "reason": "test"})
        return reply(verdicts), {"finish_reason": "stop", "usage": {"prompt_tokens": 1, "completion_tokens": 1}}

    return call


def review_until(folder: Path, last: str, caller=None) -> Path:
    """Create a review and run it through step `last` (inclusive) with the local stand-ins."""
    order = ["new", "question", "criteria", "known_papers", "search", "screen", "check", "present"]
    for step in order[: order.index(last) + 1]:
        if step == "new":
            steps.new(folder)
        elif step == "question":
            steps.question(folder, "Does motor unit firing rate fall as recruitment threshold rises?", "claim")
        elif step == "criteria":
            steps.criteria(
                folder,
                ["human motor units, firing rate versus recruitment threshold"],
                ["animal studies"],
                ["firing rate that rises with recruitment threshold"],
            )
        elif step == "known_papers":
            steps.known_papers(folder, [ANCHOR], [NEGATIVE], lookup=lookup)
        elif step == "search":
            steps.run_search(folder, "motor unit AND recruitment threshold", searchers=searchers())
        elif step == "screen":
            steps.run_screen(folder, caller=caller or honest_caller())
        elif step == "check":
            steps.run_check(folder)
        elif step == "present":
            steps.present(folder)
    return folder
