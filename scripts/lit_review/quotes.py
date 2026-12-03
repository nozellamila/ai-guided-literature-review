"""Checking that a screener's quote is really in the abstract it was shown.

The check exists to catch a sentence that is not in the record at all. It is deliberately blind to
differences that are not wording: publisher markup inside the quoted span (`<i>p</i> = 0.023`),
Unicode dashes and quotes, a hyphen left at a line break, a control character where a glyph had no
mapping. Every rule is applied to the quote and to the abstract alike, so it can only admit a quote
that differs from the text in typography, never in words.

Two limits keep a match from being chance: each part of a quote must have at least `MIN_WORDS`
words, and a part must match whole words (the letters "no" inside "known" are not the word "no").
"""

from __future__ import annotations

import html
import re
import unicodedata

_INLINE_TAGS = "i|b|em|strong|sup|sub|u|span|it|bold|italic"
_INLINE_MARKUP = re.compile(rf"</?(?:{_INLINE_TAGS})(?:\s+[^<>]{{0,60}})?/?>", re.I)
_BLOCK_MARKUP = re.compile(r"</?[A-Za-z][A-Za-z0-9]{0,14}(?:\s+[^<>]{0,60})?/?>")
_LINEBREAK_HYPHEN = re.compile(r"(?<=[A-Za-zﬀ-ﬆ])-\s+(?=[a-zﬀ-ﬆ])")
_NUMBER_ONLY_LINE = re.compile(r"\n[ \t]*\d+[ \t]*(?=\n)")
_UNMAPPED_GLYPH = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f�]")
_ELLIPSIS = re.compile(r"\s*(?:\.\.\.|…)\s*")

MIN_WORDS = 5
"""Fewest words in each part of a quote. A judgment, not a published threshold: long enough that a
part is unlikely to be in an abstract by chance, short enough for an honest phrase."""


def norm(s: str) -> str:
    """Fold typography (markup, entities, Unicode punctuation, spacing), never wording."""
    s = _UNMAPPED_GLYPH.sub(" ", s)
    s = _INLINE_MARKUP.sub("", s)
    s = _NUMBER_ONLY_LINE.sub("\n", s)
    s = _LINEBREAK_HYPHEN.sub("", s)
    s = _BLOCK_MARKUP.sub(" ", s)
    s = html.unescape(s)
    s = unicodedata.normalize("NFKC", s)
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    for dash in "–—−‐‑":
        s = s.replace(dash, "-")
    return re.sub(r"\s+", " ", s).strip().lower()


def _dehyphen(s: str) -> str:
    # Underscores go with hyphens: a subscript (`FR<sub>MEAN</sub>`) loses its tags in the
    # abstract and reads `frmean`, while a screener typing it plainly writes `FR_MEAN`. Same
    # words, different typography, so both sides drop the underscore alike.
    return s.replace("-", "").replace("_", "")


def _despace(s: str) -> tuple[str, list[int]]:
    """`s` without whitespace, and for each kept character its position in `s`."""
    kept = [(i, c) for i, c in enumerate(s) if not c.isspace()]
    return "".join(c for _, c in kept), [i for i, _ in kept]


def _whole_words_at(hay: str, start: int, end: int) -> bool:
    """True if `hay[start:end]` does not begin or end in the middle of a word."""
    starts_clean = start == 0 or not (hay[start - 1].isalnum() and hay[start].isalnum())
    ends_clean = end == len(hay) or not (hay[end - 1].isalnum() and hay[end].isalnum())
    return starts_clean and ends_clean


def _found(part: str, hay: str) -> bool:
    """True if `part` is in `hay` as whole words, ignoring hyphens, underscores, then spacing."""
    for p, h in ((part, hay), (_dehyphen(part), _dehyphen(hay))):
        at = h.find(p)
        while at != -1:
            if _whole_words_at(h, at, at + len(p)):
                return True
            at = h.find(p, at + 1)
    # Last, spacing alone (`p=0.02` against `p = 0.02`): the match is mapped back to the spaced
    # text, so its two ends must still fall on word edges there.
    h = _dehyphen(hay)
    p_s, _ = _despace(_dehyphen(part))
    h_s, pos = _despace(h)
    at = h_s.find(p_s) if p_s else -1
    while at != -1:
        if _whole_words_at(h, pos[at], pos[at + len(p_s) - 1] + 1):
            return True
        at = h_s.find(p_s, at + 1)
    return False


def parts(quote: str) -> list[str]:
    """The parts of a quote, split at each ellipsis, typography folded, empty parts dropped."""
    return [f for f in _ELLIPSIS.split(norm(quote)) if f]


def too_short(quote: str | None) -> bool:
    """True if some part of the quote has fewer than `MIN_WORDS` words."""
    return any(len(p.split()) < MIN_WORDS for p in parts(quote or ""))


def quote_ok(quote: str | None, shown: str | None) -> bool | None:
    """True if `quote` is in `shown`, False if not, None if there is nothing to check.

    None and False are kept apart on purpose: a record nobody could check must never be shown as
    one that passed. A quote joined by an ellipsis is checked part by part, because the screening
    prompt allows eliding between two spans of one abstract. Every part counts: each must have at
    least `MIN_WORDS` words and be found as whole words, or the quote is False.
    """
    q = (quote or "").strip()
    if not q or not shown:
        return None
    found_parts = parts(q)
    if not found_parts or too_short(q):
        return False
    hay = norm(shown)
    return all(_found(p, hay) for p in found_parts)
