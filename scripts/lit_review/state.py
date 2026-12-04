"""The review folder, its step log, and the gate that keeps the steps in order.

Every step writes its files, then closes by storing a SHA-256 checksum of each one in `state.json`.
Before any step runs, every earlier step must be closed and its files must still match their
checksums. So a criterion edited after the search, or a known paper added after the results were
seen, stops the review instead of passing silently. The only way to change a closed step is
`amend`, which is itself written into the log and moves the old files aside, never deleting them.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

from . import TOOL_VERSION

STEPS = ["question", "criteria", "known_papers", "search", "screen", "check", "present"]
"""The closable steps, in order. Deciding (step 8) never closes: it runs until every candidate has
a decision, and it is gated on `present` being closed."""

STEP_LABELS = {
    "question": "1. Question",
    "criteria": "2. Criteria",
    "known_papers": "3. Known papers",
    "search": "4. Search",
    "screen": "5. Screen",
    "check": "6. Check",
    "present": "7. Results",
    "decide": "8. Decisions",
}

REVIEW_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{2,60}$")


class GateError(Exception):
    """A step was asked to run out of order, or a closed step's files changed."""


def now() -> str:
    """UTC timestamp, second precision, ISO 8601."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def reviews_home() -> Path:
    """Where review folders live.

    In the Claude app the outputs folder is the one the researcher can download from, so a review
    there is always one click from being saved. Elsewhere, `./reviews` under the current folder.
    `AI_REVIEW_HOME` overrides both.
    """
    override = os.environ.get("AI_REVIEW_HOME")
    if override:
        return Path(override)
    outputs = Path("/mnt/user-data/outputs")
    if outputs.is_dir():
        return outputs / "reviews"
    return Path.cwd() / "reviews"


def sha256_file(path: Path) -> str:
    """Hex SHA-256 of a file's bytes."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def review_dir(review_id: str, home: Path | None = None) -> Path:
    """The folder of one review. Raises if the id is not a plain lowercase slug."""
    if not REVIEW_ID_RE.match(review_id):
        raise ValueError(f"Review id {review_id!r} must be 3 to 61 characters: lowercase letters, digits, hyphens.")
    return (home or reviews_home()) / review_id


def load(folder: Path) -> dict:
    """Read `state.json`. Raises if the folder is not a review."""
    path = folder / "state.json"
    if not path.is_file():
        raise FileNotFoundError(f"No review at {folder} (state.json is missing).")
    return json.loads(path.read_text(encoding="utf-8"))


def save(folder: Path, state: dict) -> None:
    """Write `state.json` atomically enough for one process: temp file, then replace."""
    tmp = folder / "state.json.tmp"
    tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(folder / "state.json")


def create(folder: Path, rules_version: str) -> dict:
    """Start a new review folder. Refuses to overwrite an existing one."""
    if folder.exists():
        raise FileExistsError(f"A review already exists at {folder}. Choose another id.")
    folder.mkdir(parents=True)
    state = {
        "review_id": folder.name,
        "created_at": now(),
        "tool_version": TOOL_VERSION,
        "rules_version": rules_version,
        "steps": {},
        "log": [{"at": now(), "event": "created"}],
    }
    save(folder, state)
    return state


def log(state: dict, event: str, **detail: object) -> None:
    """Append one event to the review's log. The log is never edited, only appended to."""
    state["log"].append({"at": now(), "event": event, **detail})


def is_closed(state: dict, step: str) -> bool:
    """True when the step has been closed and not reopened since."""
    return "closed_at" in state["steps"].get(step, {})


def verify_closed(folder: Path, state: dict, step: str) -> None:
    """Raise unless `step` is closed and every file it wrote still matches its checksum."""
    if not is_closed(state, step):
        raise GateError(f"Step '{STEP_LABELS[step]}' is not finished yet. Finish it first.")
    for rel, digest in state["steps"][step]["files"].items():
        path = folder / rel
        if not path.is_file():
            raise GateError(
                f"'{rel}' from step '{STEP_LABELS[step]}' is missing. A closed step's files must "
                "not be removed; use amend to redo the step."
            )
        if sha256_file(path) != digest:
            raise GateError(
                f"'{rel}' was changed after step '{STEP_LABELS[step]}' was finished. Agreed steps "
                "cannot change silently; use amend, which records the change and its reason."
            )


def require_before(folder: Path, state: dict, step: str) -> None:
    """Gate for running `step`: every earlier step closed and intact, and `step` itself open.

    `decide` is gated on all closable steps.
    """
    upto = STEPS if step == "decide" else STEPS[: STEPS.index(step)]
    for earlier in upto:
        verify_closed(folder, state, earlier)
    if step != "decide" and is_closed(state, step):
        raise GateError(f"Step '{STEP_LABELS[step]}' is already finished. To redo it, use amend with a reason.")


def close(folder: Path, state: dict, step: str, files: list[str], **detail: object) -> None:
    """Close `step`: record the checksum of each file it wrote, and log it."""
    state["steps"][step] = {
        "closed_at": now(),
        "files": {rel: sha256_file(folder / rel) for rel in files},
        **detail,
    }
    log(state, "closed", step=step)
    save(folder, state)


UNFINISHED_WORK = {"screen": "5_screen"}
"""Steps that leave work on disk before they finish. An amend of an earlier step sets it aside too,
because that work was done on what the amend changes."""


def amend(folder: Path, state: dict, step: str, reason: str) -> list[str]:
    """Reopen `step` and every later closed step, moving their files aside. Returns reopened steps.

    Nothing is deleted: the files go to `superseded/<timestamp>/`, and the log records the reason.
    An unfinished later step's work (a screen stopped partway) moves aside with them.
    Decisions are kept, because they belong to the researcher. Each names its paper, so it follows
    that paper if the records are renumbered, and is not shown if the paper is no longer found.
    """
    if step not in STEPS:
        raise ValueError(f"Unknown step {step!r}. Steps: {', '.join(STEPS)}.")
    if not reason.strip():
        raise ValueError("An amend needs a reason; it is written into the review's log.")
    if not is_closed(state, step):
        raise GateError(f"Step '{STEP_LABELS[step]}' is not finished, so there is nothing to amend.")
    stamp = now().replace(":", "")
    reopened, set_aside = [], []
    for later in STEPS[STEPS.index(step) :]:
        if not is_closed(state, later):
            partial = UNFINISHED_WORK.get(later)
            if later != step and partial and (folder / partial).exists():
                dst = folder / "superseded" / stamp / partial
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(folder / partial), str(dst))
                set_aside.append(partial)
            continue
        for rel in state["steps"][later]["files"]:
            src = folder / rel
            if src.exists():
                dst = folder / "superseded" / stamp / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(src), str(dst))
        state["steps"].pop(later)
        reopened.append(later)
    log(state, "amended", step=step, reason=reason.strip(), reopened=reopened, set_aside=set_aside)
    save(folder, state)
    return reopened
