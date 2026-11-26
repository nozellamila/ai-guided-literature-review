# AGENTS.md

Guidance for coding agents working on this repository.

## Project

**ai-guided-literature-review**: a Claude skill and a standard-library Python tool that runs a
literature review in eight fixed, checked steps. Users are researchers with no technical background,
so everything they read (README, SKILL.md, messages printed by the tool) is plain language.

```
SKILL.md                the walkthrough the chat follows
RULES.md                the rigor rules, each naming the test that proves it
README.md, README.pt-BR.md   setup guides (English, Portuguese), kept in step with each other
prompts/screen.md       the fixed screening prompt
scripts/review.py       command line, one subcommand per step
scripts/lit_review/     state (gate, checksums), records, search, net (keys, HTTP), screen,
                        check, quotes, page, xlsx, steps
tests/                  test_rules.py (one test per rule + the self-check), helpers.py
tools/build_skill.py    builds the zip users upload
```

## Commands

```bash
make test     # python -m pytest
make lint     # ruff check + ruff format --check
make fmt      # ruff format (rewrites files)
make check    # lint + test, run before presenting any change
make skill    # dist/ai-guided-literature-review.zip
```

## Rules that are specific to this tool

- **Standard library only** in `scripts/`. The tool must run in a fresh sandbox with nothing
  installed. Ruff and pytest are development tools only.
- **Python 3.10+** syntax only (sandboxes and users' machines vary).
- **A rule lives in three places or nowhere:** a section in `RULES.md`, the code that enforces it,
  and a test in `tests/test_rules.py` named in that section. `test_every_rule_has_a_test` fails
  otherwise. Changing a rule bumps `Rules version:` in `RULES.md`.
- **Keys** are read only in `scripts/lit_review/net.py`, and never printed or written to a review.
- **Every network dependency is a parameter** (`searchers`, `lookup`, `caller`), so tests run the
  real procedure with local stand-ins. No mocking, no patching.
- **Nothing is deleted from a review.** Superseded files move to `superseded/`; logs only append.
- **Both READMEs change together.**
- No internal tracking ids, plan names or workflow jargon in anything that ships.

## Code and test style

Functions over classes; fail fast with specific exceptions and plain messages; type hints and short
docstrings on public functions; comments explain why. pytest only, Arrange / Act / Assert, real
objects, assert on outcomes and on exception messages.
