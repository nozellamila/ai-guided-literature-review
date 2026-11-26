"""Screening: two independent passes, A and B, by a model called outside the chat.

Each screener sees only the fixed prompt (`prompts/screen.md`), the review's criteria, and the
records. It never sees the chat, the question's framing, the known papers, or the other screener.
A and B differ on purpose: B reads the records in a shuffled order (seed recorded), and each can be
set to a different model. Every call is recorded: model, prompt checksum, tokens, time, and the raw
reply, which is never deleted. An interrupted screen resumes where it stopped.
"""

from __future__ import annotations

import hashlib
import json
import random
import re
import time
from pathlib import Path

from . import net
from .state import now

PROMPT_PATH = net.TOOL_ROOT / "prompts" / "screen.md"
FENCE_RE = re.compile(r"^```[a-zA-Z]*\s*|\s*```$")

DEFAULT_SCREENER = {
    "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
    "model": "gemini-2.5-flash",
    "key_name": "GEMINI_API_KEY",
    "extra": {"reasoning_effort": "none"},
}


class ScreenError(Exception):
    """A screener reply could not be used after a retry; its raw text is kept on disk."""


def shown_text(record: dict, abstract_chars: int) -> str:
    """Exactly what the screener is shown for one record. The quote check runs against this."""
    abstract = (record.get("abstract") or "").strip()
    if len(abstract) > abstract_chars:
        abstract = abstract[:abstract_chars].rstrip() + " [abstract cut here]"
    return f"Title: {record.get('title') or ''}\nAbstract: {abstract or '(no abstract available)'}"


def render_record(record: dict, abstract_chars: int) -> str:
    """One record as it appears in the prompt."""
    meta = ", ".join(str(x) for x in (record.get("year"), record.get("journal")) if x)
    return f"### {record['rid']} ({meta})\n{shown_text(record, abstract_chars)}"


def build_prompt(criteria: str, batch: list[dict], abstract_chars: int) -> str:
    """The fixed template with the criteria and the batch's records filled in, nothing else."""
    template = PROMPT_PATH.read_text(encoding="utf-8")
    records = "\n\n".join(render_record(r, abstract_chars) for r in batch)
    return template.replace("{{CRITERIA}}", criteria.strip()).replace("{{RECORDS}}", records)


def order_for(records: list[dict], side: str, seed: int) -> list[dict]:
    """A reads in id order; B reads in an order shuffled with the recorded seed."""
    if side == "A":
        return list(records)
    shuffled = list(records)
    random.Random(seed).shuffle(shuffled)
    return shuffled


def parse_reply(text: str, rids: list[str]) -> dict[str, dict]:
    """Parse one batch reply. Raises `ScreenError` unless every id appears exactly once."""
    body = FENCE_RE.sub("", text.strip())
    out: dict[str, dict] = {}
    for line in body.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            obj = json.loads(line)
        except ValueError as e:
            raise ScreenError(f"A reply line is not valid JSON: {line[:120]!r}") from e
        rid = obj.get("rid")
        if rid not in rids:
            raise ScreenError(f"The reply names a record that was not in the batch: {rid!r}")
        if rid in out:
            raise ScreenError(f"The reply answers record {rid} twice.")
        if not isinstance(obj.get("include"), bool):
            raise ScreenError(f"Record {rid}: 'include' must be true or false.")
        out[rid] = {
            "include": obj["include"],
            "quote": str(obj.get("quote") or "").strip(),
            "reason": str(obj.get("reason") or "").strip(),
        }
    missing = [r for r in rids if r not in out]
    if missing:
        raise ScreenError(f"The reply left out {len(missing)} record(s): {', '.join(missing[:5])}")
    return out


def call_model(screener: dict, prompt: str) -> tuple[str, dict]:
    """One request in the OpenAI-compatible chat format. Returns (reply text, token usage)."""
    body = {
        "model": screener["model"],
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0,
        **screener.get("extra", {}),
    }
    url = screener["base_url"].rstrip("/") + "/chat/completions"
    data, _ = net.request_json(url, body=body, bearer=net.read_key(screener["key_name"]), timeout=300)
    text = data["choices"][0]["message"]["content"] or ""
    return text, data.get("usage", {})


def run_side(
    folder: Path,
    side: str,
    records: list[dict],
    criteria: str,
    screener: dict,
    batch_size: int,
    abstract_chars: int,
    seed: int,
    caller=call_model,
) -> int:
    """Screen every not-yet-screened record for one side. Returns how many were screened now.

    `caller` is the function that talks to the model; tests pass a local one so the procedure runs
    with no network.
    """
    out_dir = folder / "5_screen"
    (out_dir / "raw").mkdir(parents=True, exist_ok=True)
    verdicts_path = out_dir / f"screen_{side}.jsonl"
    done = set()
    if verdicts_path.is_file():
        done = {json.loads(line)["rid"] for line in verdicts_path.read_text(encoding="utf-8").splitlines() if line}
    todo = [r for r in order_for(records, side, seed) if r["rid"] not in done]
    batch_no = len(list((out_dir / "raw").glob(f"{side}_batch*.txt")))
    for start in range(0, len(todo), batch_size):
        batch = todo[start : start + batch_size]
        rids = [r["rid"] for r in batch]
        prompt = build_prompt(criteria, batch, abstract_chars)
        parsed, last_error = None, None
        for attempt in (1, 2):
            batch_no += 1
            began = time.time()
            text, usage = caller(screener, prompt)
            (out_dir / "raw" / f"{side}_batch{batch_no:04d}.txt").write_text(text, encoding="utf-8")
            entry = {
                "side": side,
                "batch": batch_no,
                "attempt": attempt,
                "at": now(),
                "seconds": round(time.time() - began, 1),
                "model": screener["model"],
                "host": screener["base_url"].split("/")[2],
                "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
                "rids": rids,
                "tokens_in": usage.get("prompt_tokens"),
                "tokens_out": usage.get("completion_tokens"),
            }
            try:
                parsed = parse_reply(text, rids)
                entry["ok"] = True
            except ScreenError as e:
                last_error, entry["ok"], entry["error"] = e, False, str(e)
            with (out_dir / "manifest.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps(entry) + "\n")
            if parsed:
                break
        if not parsed:
            raise ScreenError(
                f"Screener {side} gave an unusable reply twice for one batch ({last_error}). "
                "The raw replies are kept in 5_screen/raw. Run the screen again to retry; "
                "records already screened are kept."
            )
        with verdicts_path.open("a", encoding="utf-8") as f:
            for rid in rids:
                f.write(json.dumps({"rid": rid, **parsed[rid]}, ensure_ascii=False) + "\n")
    return len(todo)


def load_verdicts(folder: Path, side: str) -> dict[str, dict]:
    """rid -> verdict for one side."""
    path = folder / "5_screen" / f"screen_{side}.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    return {r["rid"]: r for r in rows}
