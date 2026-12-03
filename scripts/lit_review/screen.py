"""Screening: two independent passes, A and B, by a model called outside the chat.

Each screener sees only the fixed prompt (`prompts/screen.md`), the review's criteria, the language
its reasons are written in, and the records. It never sees the chat, the question's framing, the
known papers, or the other screener. A and B differ on purpose: B reads the records in a shuffled
order (seed recorded), and each can be set to a different model.

The reply format is enforced twice. The request carries a JSON schema that the model's service
must follow (structured output), and the tool then checks every reply itself. A reply that fails
the check is refused whole: it is never repaired, completed or partly kept.

Every call is recorded: batch, try, model, prompt checksum, finish reason, tokens, time, and the
raw reply, which is never deleted. An interrupted screen resumes where it stopped.
"""

from __future__ import annotations

import hashlib
import json
import random
import time
import unicodedata
from pathlib import Path

from . import net
from .state import now

PROMPT_PATH = net.TOOL_ROOT / "prompts" / "screen.md"
REPLY_FORMAT = "json-schema verdicts, version 1"
"""Names the reply format. It is part of the screening procedure recorded with every screen."""

STRUCTURED_OUTPUT_HOSTS = {"generativelanguage.googleapis.com"}
"""Services measured to enforce the reply schema. Another service may accept the schema and then
ignore it, so a host is added here only after a test shows its replies keep to the schema even when
the prompt asks for something else."""

LANGUAGE_NAMES = {"en": "English", "pt": "Portuguese"}

FORMER_DEFAULT_MODELS = ("gemini-2.5-flash",)
"""Models that were the tool's default and are no longer offered (gemini-2.5-flash is closed to new
Google accounts). A review that stored one, untouched, is moved to the current default."""

DEFAULT_SCREENER = {
    "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
    "model": "gemini-3.8-flash",
    "key_name": "GEMINI_API_KEY",
    "extra": {"reasoning_effort": "none"},
}


class ScreenError(Exception):
    """A screener reply could not be used after a retry; its raw text is kept on disk."""


def host_of(base_url: str) -> str:
    """The host part of a URL such as `https://host/path`."""
    return base_url.split("/")[2] if "//" in base_url else base_url


def require_structured_host(base_url: str) -> None:
    """Refuse a service that has not been shown to enforce the reply schema."""
    host = host_of(base_url)
    if host not in STRUCTURED_OUTPUT_HOSTS:
        raise ScreenError(
            f"The screening service at {host} has not been tested for enforcing the reply format, "
            f"so it cannot be used. Services that can: {', '.join(sorted(STRUCTURED_OUTPUT_HOSTS))}."
        )


def prompt_template_sha256() -> str:
    """Checksum of the fixed prompt template, before any criteria or records are filled in.

    Taken over the text as read (line endings unified), so the same prompt has the same checksum
    on every computer and in the Claude app.
    """
    return hashlib.sha256(PROMPT_PATH.read_text(encoding="utf-8").encode("utf-8")).hexdigest()


PLAIN_SYMBOLS = {
    "±": "+/-", "∓": "-/+", "≤": "<=", "≥": ">=", "≦": "<=", "≧": ">=", "≠": "!=", "≈": "~",
    "∼": "~", "≃": "~", "×": "x", "÷": "/", "−": "-", "–": "-", "—": "-", "‐": "-", "‑": "-",
    "‒": "-", "’": "'", "‘": "'", "‚": "'", "“": '"', "”": '"', "„": '"', "′": "'", "″": '"',
    "°": " deg", "·": ".", "•": "-", "…": "...", "→": "->", "←": "<-", "↔": "<->", "↑": "up",
    "↓": "down", "∞": "infinity", "√": "sqrt", "∆": "Delta", "©": "(c)", "®": "(R)", "™": "(TM)",
    "⋅": ".", "⩾": ">=", "⩽": "<=", "´": "'", "½": "1/2", "¼": "1/4", "¾": "3/4",
}  # fmt: skip


def _plain_char(ch: str) -> str:
    if ch.isascii() or ch in PLAIN_SYMBOLS:
        return PLAIN_SYMBOLS.get(ch, ch)
    name = unicodedata.name(ch, "")
    if name.startswith(("GREEK SMALL LETTER ", "GREEK CAPITAL LETTER ")) and " WITH " not in name:
        word = name.rsplit(" ", 1)[1].lower()
        return word.capitalize() if "CAPITAL" in name else word
    if name == "MICRO SIGN":
        return "mu"
    is_letter = unicodedata.category(ch)[0] in "LM"
    # A compatibility form (subscript or superscript letter or digit, ordinal sign, ligature,
    # full-width letter) is written as the ordinary character it stands for. This comes before
    # letters are kept, because those forms are letters too: ₐ is a letter, and is written a.
    folded = unicodedata.normalize("NFKC", ch)
    if folded != ch:
        plain = "".join(_plain_char(c) for c in folded)
        if plain.isascii() or (is_letter and all(c.isascii() or unicodedata.category(c)[0] in "LM" for c in plain)):
            return plain
    if is_letter:
        return ch  # accented and other letters stay as they are
    return f"[{name.lower()}]" if name else ""


def plain_text(text: str) -> str:
    """The record's words with plain spacing and plain symbols, as every screener is shown them.

    A screener whose reply format is enforced by its service was seen to fall into an endless loop
    when copying a quote across a typographic space, a symbol such as ± or ≤, or subscript letters
    (MUAPₐₘₚ, an amplitude label). So every kind of space becomes one plain space, invisible
    characters go, symbols are written in plain characters (± as +/-, ≤ as <=, Greek letters by
    name), and subscript, superscript and other compatibility forms become the ordinary character
    (MUAPₐₘₚ as MUAPamp, m² as m2). Accented letters are written in their composed form and are
    otherwise unchanged, like the words. The quote check reads this same text.
    """
    text = unicodedata.normalize("NFC", text)
    words = " ".join(text.split())
    visible = "".join(ch for ch in words if unicodedata.category(ch) not in ("Cc", "Cf"))
    return " ".join("".join(_plain_char(ch) for ch in visible).split())


def shown_text(record: dict, abstract_chars: int) -> str:
    """Exactly what the screener is shown for one record. The quote check runs against this."""
    abstract = plain_text(record.get("abstract") or "")
    if len(abstract) > abstract_chars:
        abstract = abstract[:abstract_chars].rstrip() + " [abstract cut here]"
    title = plain_text(record.get("title") or "")
    return f"Title: {title}\nAbstract: {abstract or '(no abstract available)'}"


def render_record(record: dict, abstract_chars: int) -> str:
    """One record as it appears in the prompt."""
    meta = ", ".join(str(x) for x in (record.get("year"), record.get("journal")) if x)
    return f"### {record['rid']} ({meta})\n{shown_text(record, abstract_chars)}"


def build_prompt(criteria: str, batch: list[dict], abstract_chars: int, language: str) -> str:
    """The fixed template with the criteria, the reasons' language and the records, nothing else."""
    template = PROMPT_PATH.read_text(encoding="utf-8")
    records = "\n\n".join(render_record(r, abstract_chars) for r in batch)
    return (
        template.replace("{{CRITERIA}}", criteria.strip())
        .replace("{{LANGUAGE}}", LANGUAGE_NAMES[language])
        .replace("{{RECORDS}}", records)
    )


def reply_schema(rids: list[str]) -> dict:
    """The structured-output request: one verdict per record of this batch, and only those."""
    verdict = {
        "type": "object",
        "properties": {
            "rid": {"type": "string", "enum": list(rids)},
            "include": {"type": "boolean"},
            "quote": {"type": "string"},
            "reason": {"type": "string"},
        },
        "required": ["rid", "include", "quote", "reason"],
        "additionalProperties": False,
    }
    verdicts = {"type": "array", "items": verdict, "minItems": len(rids), "maxItems": len(rids)}
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "screen_batch",
            "strict": True,
            "schema": {
                "type": "object",
                "properties": {"verdicts": verdicts},
                "required": ["verdicts"],
                "additionalProperties": False,
            },
        },
    }


def order_for(records: list[dict], side: str, seed: int) -> list[dict]:
    """A reads in id order; B reads in an order shuffled with the recorded seed."""
    if side == "A":
        return list(records)
    shuffled = list(records)
    random.Random(seed).shuffle(shuffled)
    return shuffled


def parse_reply(text: str, rids: list[str]) -> dict[str, dict]:
    """Parse one batch reply. Raises `ScreenError` unless it is exactly the agreed structure.

    The schema sent with the request should already guarantee this; the check is repeated here
    because the tool does not take a service's word for it. Nothing is repaired.
    """
    try:
        data = json.loads(text)
    except ValueError as e:
        raise ScreenError(f"The reply is not valid JSON: {text.strip()[:120]!r}") from e
    if not isinstance(data, dict) or set(data) != {"verdicts"} or not isinstance(data["verdicts"], list):
        raise ScreenError("The reply must be one JSON object holding only a 'verdicts' list.")
    out: dict[str, dict] = {}
    for obj in data["verdicts"]:
        if not isinstance(obj, dict) or set(obj) != {"rid", "include", "quote", "reason"}:
            raise ScreenError(f"Each verdict must have exactly rid, include, quote and reason: {str(obj)[:120]!r}")
        rid = obj["rid"]
        if rid not in rids:
            raise ScreenError(f"The reply names a record that was not in the batch: {rid!r}")
        if rid in out:
            raise ScreenError(f"The reply answers record {rid} twice.")
        if not isinstance(obj["include"], bool):
            raise ScreenError(f"Record {rid}: 'include' must be true or false.")
        if not isinstance(obj["quote"], str) or not isinstance(obj["reason"], str):
            raise ScreenError(f"Record {rid}: 'quote' and 'reason' must be text.")
        out[rid] = {"include": obj["include"], "quote": obj["quote"].strip(), "reason": obj["reason"].strip()}
    missing = [r for r in rids if r not in out]
    if missing:
        raise ScreenError(f"The reply left out {len(missing)} record(s): {', '.join(missing[:5])}")
    return out


def request_body(screener: dict, prompt: str, reply_format: dict, max_reply_tokens: int) -> dict:
    """The body of one screening request, in the OpenAI-compatible chat format.

    Refuses a service not shown to enforce the reply schema, so no request can go out without it.
    `max_reply_tokens` caps a runaway reply: it then ends early, is refused, and costs little.
    """
    require_structured_host(screener["base_url"])
    return {
        **screener.get("extra", {}),
        "model": screener["model"],
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0,
        "max_tokens": max_reply_tokens,
        "response_format": reply_format,
    }


def call_model(
    screener: dict,
    prompt: str,
    reply_format: dict,
    max_reply_tokens: int,
    *,
    env_file: Path | None = None,
    urlopen=None,
) -> tuple[str, dict]:
    """One request to the screening model.

    Returns (reply text, info), where info holds the finish reason and the service's full token
    usage, both written to the manifest. `env_file` and `urlopen` are passed on to `net`; only
    tests set them.
    """
    body = request_body(screener, prompt, reply_format, max_reply_tokens)
    url = screener["base_url"].rstrip("/") + "/chat/completions"
    bearer = net.read_key(screener["key_name"], env_file)
    sender = {"urlopen": urlopen} if urlopen else {}
    data, _ = net.request_json(url, body=body, bearer=bearer, timeout=300, **sender)
    choice = data["choices"][0]
    info = {"finish_reason": choice.get("finish_reason"), "usage": data.get("usage", {})}
    return choice["message"]["content"] or "", info


def run_side(
    folder: Path,
    side: str,
    records: list[dict],
    criteria: str,
    screener: dict,
    screening: dict,
    caller=call_model,
) -> int:
    """Screen every not-yet-screened batch for one side. Returns how many records were screened now.

    `screening` holds batch_size, abstract_chars, max_reply_tokens, seed and language, as recorded when the screen
    started. `caller` is the function that talks to the model; tests pass a local one so the
    procedure runs with no network.
    """
    out_dir = folder / "5_screen"
    raw_dir = out_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    verdicts_path = out_dir / f"screen_{side}.jsonl"
    done = set()
    if verdicts_path.is_file():
        done = {json.loads(line)["rid"] for line in verdicts_path.read_text(encoding="utf-8").splitlines() if line}
    size = screening["batch_size"]
    order = order_for(records, side, screening["seed"])
    screened = 0
    # Batches are cut from the side's full order, so a batch keeps its number across resumed runs
    # and every try of the same batch is filed under that number.
    for index, start in enumerate(range(0, len(order), size), start=1):
        batch = order[start : start + size]
        rids = [r["rid"] for r in batch]
        already = [r for r in rids if r in done]
        if len(already) == len(rids):
            continue
        if already:
            raise ScreenError(f"Screener {side}, batch {index}: only part of it is recorded. The screen must be restarted.")
        prompt = build_prompt(criteria, batch, screening["abstract_chars"], screening["language"])
        reply_format = reply_schema(rids)
        parsed, last_error = None, None
        for _ in (1, 2):
            tries = len(list(raw_dir.glob(f"{side}_b{index:04d}_try*.txt"))) + 1
            reply_file = f"{side}_b{index:04d}_try{tries}.txt"
            began = time.time()
            text, info = caller(screener, prompt, reply_format, screening["max_reply_tokens"])
            (raw_dir / reply_file).write_text(text, encoding="utf-8")
            usage = info.get("usage") or {}
            entry = {
                "side": side,
                "batch_index": index,
                "try": tries,
                "reply_file": f"raw/{reply_file}",
                "at": now(),
                "seconds": round(time.time() - began, 1),
                "model": screener["model"],
                "host": host_of(screener["base_url"]),
                "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
                "rids": rids,
                "finish_reason": info.get("finish_reason"),
                "tokens_in": usage.get("prompt_tokens"),
                "tokens_out": usage.get("completion_tokens"),
                "usage": usage,
            }
            try:
                parsed = parse_reply(text, rids)
                entry["ok"] = True
            except ScreenError as e:
                last_error, entry["ok"], entry["error"] = e, False, str(e)
            with (out_dir / "manifest.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
            if parsed:
                break
        if not parsed:
            cut = " The reply was cut off by the service's length limit." if entry["finish_reason"] == "length" else ""
            raise ScreenError(
                f"Screener {side} gave an unusable reply twice for batch {index} ({last_error}).{cut} "
                "The raw replies are kept in 5_screen/raw. Running the screen again sends the same request, "
                "which usually gets the same reply. To start the screen over, on record, use restart-screen "
                "with a reason; nothing is deleted."
            )
        with verdicts_path.open("a", encoding="utf-8") as f:
            for rid in rids:
                f.write(json.dumps({"rid": rid, **parsed[rid]}, ensure_ascii=False) + "\n")
        screened += len(rids)
    return screened


def load_verdicts(folder: Path, side: str) -> dict[str, dict]:
    """rid -> verdict for one side."""
    path = folder / "5_screen" / f"screen_{side}.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    return {r["rid"]: r for r in rows}
