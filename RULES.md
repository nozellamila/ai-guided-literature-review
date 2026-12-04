# The rules this tool follows

Rules version: 7

An AI can make a literature review faster. It can also make it look rigorous while quietly
skipping the parts that make it trustworthy. These rules are what keep the second from happening.
Each one is enforced by the tool's code, not by a promise in a chat, and each has an automatic test
that proves it. If a rule is added here without a test, the tool's own self-check fails.

Every review records the version of these rules it ran under, on its results page.

### 1. The steps run in a fixed order

A step cannot run before the previous step is finished: question, criteria, known papers, search,
screening, check, results, decisions. The order exists so that what you are looking for is decided
before you see what you found.

Test: `tests/test_rules.py::test_steps_run_in_order`

### 2. A change to what was agreed is caught

When a step finishes, the tool stores a fingerprint (checksum) of every file it wrote. If a file is
changed afterwards, for example criteria edited after the search, the review stops and says so.
To change a finished step on purpose, use `amend`: it asks for a reason, writes it into the review's
log, and moves the old files aside instead of deleting them.

This catches accidental edits and honest mistakes, by you or by Claude. It does not stop a
deliberate one: the fingerprints are kept in the review's own folder (`state.json`), so someone who
edits a file and then `state.json` to match is not stopped. What lets another person check a review
is that nothing is deleted: every file, the log and the fingerprints stay, and the results page
carries the run record.

Test: `tests/test_rules.py::test_changed_agreed_file_stops_review`
Test: `tests/test_rules.py::test_amend_keeps_old_files_and_reason`

### 3. The question says what the review is for and what it reads

The question is one sentence, with its purpose: mapping a topic, or testing a claim. The review also
states up front that only titles and abstracts are read.

Test: `tests/test_rules.py::test_question_records_purpose_and_scope`

### 4. The criteria must say what would count as evidence against

A review that only looks for support finds support. The criteria step does not finish until it
says what kind of paper would count against the idea, and those papers must be included too.

Test: `tests/test_rules.py::test_criteria_require_evidence_against`

### 5. Known papers are registered before the search

At least one paper the search must find (a must-find paper) is registered before searching, so the
search can prove it reaches the right literature. Optionally, papers the screeners must leave out
(must-exclude papers) test whether the screeners apply the criteria. Every DOI is checked when it
is registered. The screeners are never told which papers these are.

Test: `tests/test_rules.py::test_known_papers_required_and_checked`

### 6. The search runs exactly the saved query, and every attempt is recorded

The query is run in full on every source, in titles and abstracts only, because the screeners
read only titles and abstracts: OpenAlex searches title and abstract (`title_and_abstract.search`),
Europe PMC gets the query wrapped as `TITLE_ABS:(...)`. The exact text sent to each source is
recorded and shown on the results page. Every version tried is recorded with its date and counts. A search that matches more records than the review's limit stops and says so; it is never
cut short silently, because a cut-off list looks complete.

Test: `tests/test_rules.py::test_every_query_version_recorded`
Test: `tests/test_rules.py::test_too_many_records_stops`
Test: `tests/test_rules.py::test_every_source_searches_titles_and_abstracts`

### 7. A missing must-find paper keeps the search open

If the search did not retrieve a must-find paper, the search step does not finish. The query is
revised and run again, and the earlier attempt stays on record.

Test: `tests/test_rules.py::test_missing_must_find_keeps_search_open`

### 8. Duplicates are merged on the title, never on a DOI alone, and every removal is counted

The same paper found in two sources becomes one record. Titles are compared after removing markup
and accents. A DOI shared by several different titles is not trusted as a merge key. Conference
tables of contents indexed as papers are removed, and the number removed is shown.

Test: `tests/test_rules.py::test_duplicates_merge_on_title_not_doi_alone`
Test: `tests/test_rules.py::test_proceedings_contents_dropped_and_counted`

### 9. Screening runs outside the chat, with a fixed prompt, and everything is recorded

The screener is an AI model called by the tool, not the chat you are talking to. It receives a
fixed prompt holding only the criteria, the records and the language its reasons are written in:
nothing from the conversation, and nothing about the known papers. The model, its settings, the
prompt's fingerprint, the tokens used, how each reply ended, and every raw reply are kept. Every
try of a batch is filed under that batch's number and its try number.

The format of each reply is enforced twice. The request tells the model's service the exact shape
the reply must have, one answer for each record of the batch and no other, and only services shown
to enforce that shape can be chosen. Then the tool checks every reply itself: every record answered
exactly once, no record that was not in the batch, and a plain true or false for each. A reply that
fails is refused whole. It is never repaired, completed, or partly kept.

Records are shown to the screener in plain characters, the same way for every record: typographic
spaces (no-break, thin) become ordinary spaces, invisible characters are removed, symbols are
written plainly (± as +/-, ≤ as <=, Greek letters by name), and subscript, superscript and other
look-alike forms become the ordinary character (MUAPₐₘₚ as MUAPamp, m² as m2). Accented letters and
words are unchanged, and the quote check reads this same text. A screener copying a quote across
one of those characters was seen to loop without end; a cap on the length of each reply also stops
any runaway early and cheaply.

Test: `tests/test_rules.py::test_records_shown_with_plain_spacing`
Test: `tests/test_rules.py::test_compatibility_forms_shown_as_ordinary_characters`
Test: `tests/test_rules.py::test_screener_prompt_holds_only_criteria_and_records`
Test: `tests/test_rules.py::test_every_call_recorded_and_raw_kept`
Test: `tests/test_rules.py::test_reply_format_requested_and_checked`
Test: `tests/test_rules.py::test_untested_screening_service_refused`

### 10. Two independent screens, made different on purpose

Two screeners, A and B, judge every record without seeing each other. B reads the records in a
shuffled order, and each can be a different model.

Test: `tests/test_rules.py::test_two_screens_read_different_orders`

### 11. A screen runs under one procedure, and a screen that cannot finish restarts whole, on record

Both screeners, and every batch of each, are judged under the same procedure: the same tool
version, rules, prompt and reply format, recorded when the screen starts. If the tool changes in
the middle of a screen, the screen does not continue, because half its answers would come from one
procedure and half from another.

When a screen cannot go on, for example because one batch is refused every time, `restart-screen`
starts it over with a reason. The whole unfinished screen moves to `superseded/` (nothing is
deleted), the reason goes into the review's log and onto the results page, and both screeners start
again from the first record. The screeners can be changed before the new screen starts.

The settings a screen runs with are recorded when it starts, and it never runs with one missing. A
review created by an earlier version may lack a setting added since; the tool's default is used and
recorded as the tool's default, never as the researcher's choice, and the review's own settings
file is left as it was. A screen whose recorded settings lack something it needs is refused before
any request is sent, and is started over with `restart-screen`.

A screener the researcher never chose, still set to a former default model that is no longer
offered, follows the tool's current default when a screen starts. It is recorded as the tool's
default, naming the model it replaced. A screener the researcher chose is never changed.

A screen stopped partway was judged on the criteria and records of that moment. If an earlier step
is redone with `amend`, the unfinished screen moves to `superseded/` with it, and the log names it,
so its answers never count for criteria or records they were not given on.

Test: `tests/test_rules.py::test_screen_does_not_resume_under_another_procedure`
Test: `tests/test_rules.py::test_restart_screen_keeps_old_answers_and_reason`
Test: `tests/test_rules.py::test_settings_an_older_review_lacks_are_filled_as_tool_defaults`
Test: `tests/test_rules.py::test_screen_with_incomplete_recorded_settings_is_refused`
Test: `tests/test_rules.py::test_unchosen_screener_follows_current_default`
Test: `tests/test_rules.py::test_amend_sets_aside_unfinished_screen`

### 12. Every inclusion quotes the abstract, and the quote is checked

A screener that includes a record must copy the words from the abstract that justify it. The tool
checks that those words are really there, ignoring typography (markup, dashes, spacing) but never
wording. A quote may skip text with "...", and then every part counts: each part must have at
least 5 words (a judgment, not a published threshold) and must be found as whole words, so a word
hidden inside a longer one ("no" in "known") does not count. This proves the words are in the
abstract; whether they justify the inclusion is still yours to judge. An inclusion without a real quote does not count: that one answer is set aside, the record
is flagged and shown first, and you read it and decide. The rest of the review stands, and the
agreement between the screeners is measured only on answers that stand.

Test: `tests/test_rules.py::test_misquote_sets_aside_only_that_answer`
Test: `tests/test_rules.py::test_quote_check_ignores_typography_not_wording`
Test: `tests/test_rules.py::test_quote_check_checks_every_piece_of_an_elided_quote`
Test: `tests/test_rules.py::test_quote_check_needs_five_whole_words_per_part`

### 13. The known papers test the screeners

The check fails if no screener included a must-find paper with a real quote, or if a screener
included a must-exclude paper. A failed check stops the review until it is fixed; it is never worked around.

Test: `tests/test_rules.py::test_must_find_excluded_by_both_fails`
Test: `tests/test_rules.py::test_must_find_with_false_quote_fails`
Test: `tests/test_rules.py::test_must_exclude_included_fails`

### 14. Agreement is reported, with no invented pass mark

How often A and B agree is reported, both as a plain share and as kappa (agreement beyond what
chance would give). No threshold is invented for it. Every disagreement goes to the researcher.

Test: `tests/test_rules.py::test_low_agreement_is_reported_not_failed`

### 15. The results page shows every record, and says what was not done

Every screened record is on the page with both screeners' answers, disagreements first. The page
lists the sources searched and the ones not searched, the caveats, and the full record of how the
review was run. Nothing is summarised away.

Test: `tests/test_rules.py::test_page_shows_every_record_and_caveats`
Test: `tests/test_rules.py::test_left_out_source_listed_as_not_searched`

### 16. Only the researcher decides, with a reason, and decisions are never erased

The screeners only propose. A decision needs the researcher's reason, is recorded with its date and
how it was entered, and cannot be made while the check has failed. A blank cell in a returned
decision sheet never erases an earlier decision.

A decision belongs to a paper, not to its record number. Each one names its paper (by DOI, or by
title when there is none), so if redoing an earlier step renumbers the records, the decision moves
with its paper; a decision whose paper is no longer among the records stays in the log but is not
shown as current. A returned sheet is checked whole before anything is recorded: a sheet made
before the records changed, a row that is not a record, or a decision without a reason is refused,
and nothing from that sheet is recorded.

Test: `tests/test_rules.py::test_decision_needs_reason`
Test: `tests/test_rules.py::test_no_decision_after_failed_check`
Test: `tests/test_rules.py::test_blank_sheet_cell_keeps_decision`
Test: `tests/test_rules.py::test_decision_follows_its_paper_not_its_number`

### 17. An empty result is never presented as a finding

The check passes only if a must-find paper reaches the researcher, so a review that passes always
includes at least one record. An empty result therefore always arrives with a failed check that
explains it: the search, the criteria or the screeners missed something, and the page says which.

Test: `tests/test_rules.py::test_nothing_found_reported_only_when_checked`

### 18. Keys never enter a review

API keys are read from the environment or a private file, or added by the app on the way out. They
are never printed, and never written into any file of a review. Only a name ending in `_API_KEY`
is read as a key, so no other setting on the computer can be sent as one. A request is never
followed to another website, so a key goes only to the service it was meant for.

Test: `tests/test_rules.py::test_no_key_written_to_review`
Test: `tests/test_rules.py::test_only_api_key_names_are_read_as_keys`
Test: `tests/test_rules.py::test_key_never_follows_a_redirect_to_another_host`

### 19. Every review records which version of the tool and of these rules it ran under

The versions are recorded when the review is created and again by every step when it finishes, so
a step redone after an update shows the rules it actually ran under.

The tool has one version number. The version recorded in a review, the one the tool names when it
contacts an online service, and the one in the package description are the same.

Test: `tests/test_rules.py::test_review_records_versions`
Test: `tests/test_rules.py::test_one_version_number`
