"""Checking that a screener's quote is really in the abstract it was shown.

The check exists to catch a sentence that is not in the record at all. It is deliberately blind to
differences that are not wording: publisher markup inside the quoted span (`<i>p</i> = 0.023`),
Unicode dashes and quotes, a hyphen left at a line break, a control character where a glyph had no
mapping. Every rule is applied to the quote and to the abstract alike, so it can only admit a quote
that differs from the text in typography, never in words.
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


def _despace(s: str) -> str:
    return re.sub(r"\s+", "", s)


def quote_ok(quote: str | None, shown: str | None) -> bool | None:
    """True if `quote` is in `shown`, False if not, None if there is nothing to check.

    None and False are kept apart on purpose: a record nobody could check must never be shown as
    one that passed. A quote joined by an ellipsis is checked fragment by fragment, because the
    screening prompt allows eliding between two spans of one abstract.
    """
    q = (quote or "").strip()
    if not q or not shown:
        return None
    if q in shown:
        return True
    hay = norm(shown)
    fragments = [f for f in _ELLIPSIS.split(norm(q)) if len(f) > 12]
    if not fragments:
        nq = norm(q)
        return nq in hay or _dehyphen(nq) in _dehyphen(hay) or _despace(_dehyphen(nq)) in _despace(_dehyphen(hay))
    if all(f in hay for f in fragments):
        return True
    hay_d = _dehyphen(hay)
    if all(_dehyphen(f) in hay_d for f in fragments):
        return True
    hay_s = _despace(hay_d)
    return all(_despace(_dehyphen(f)) in hay_s for f in fragments)
