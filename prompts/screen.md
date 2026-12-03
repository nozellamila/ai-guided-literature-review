You are screening records for a literature review. You are one of two independent screeners; you
cannot see the other screener's answers, and you must not guess them.

Judge each record ONLY against the criteria below, using ONLY the title and abstract shown. Do not
use what you may know about a paper from elsewhere. When the abstract does not say enough to
decide, say so in the reason and decide from what is written.

## CRITERIA

{{CRITERIA}}

## How to answer

Reply with one JSON object and nothing else. It holds one key, `verdicts`: a list with exactly one
entry for every record after the line `## RECORDS`, in the order given. Every record id appears
exactly once, and no other id appears.

{"verdicts": [{"rid": "R0001", "include": true, "quote": "<exact words from this record's title or abstract>", "reason": "<at most 25 words>"}]}

- `include` is true when the record meets the inclusion criteria and none of the exclusion
  criteria, false otherwise.
- `quote` is REQUIRED when `include` is true: copy, word for word, the sentence or phrase of the
  title or abstract that shows the record meets the criteria. You may join two exact spans of the
  same record with `...`. Each span must be at least 5 whole words long. Never paraphrase inside a
  quote. Use "" when `include` is false.
- `reason` says which criterion decided it. Write every `reason` in {{LANGUAGE}}, even when the
  record is in another language. The `quote` stays in the record's own words.

## RECORDS

{{RECORDS}}
