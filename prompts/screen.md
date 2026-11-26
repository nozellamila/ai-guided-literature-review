You are screening records for a literature review. You are one of two independent screeners; you
cannot see the other screener's answers, and you must not guess them.

Judge each record ONLY against the criteria below, using ONLY the title and abstract shown. Do not
use what you may know about a paper from elsewhere. When the abstract does not say enough to
decide, say so in the reason and decide from what is written.

## CRITERIA

{{CRITERIA}}

## How to answer

For every record after the line `## RECORDS`, write one JSON object on its own line, in the order
given, and nothing else: no prose, no code fences, no summary. The first character of your reply is
`{`. Every record id must appear exactly once.

{"rid": "R0001", "include": true, "quote": "<exact words from this record's title or abstract>", "reason": "<at most 25 words>"}

- `include` is true when the record meets the inclusion criteria and none of the exclusion
  criteria, false otherwise.
- `quote` is REQUIRED when `include` is true: copy, word for word, the sentence or phrase of the
  title or abstract that shows the record meets the criteria. You may join two exact spans of the
  same record with `...`. Never paraphrase inside a quote. Use "" when `include` is false.
- `reason` says which criterion decided it.

## RECORDS

{{RECORDS}}
