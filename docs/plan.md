# image-token-optimizer Implementation Plan

**Goal:** a Claude Code skill that opens a smaller copy of an image when the question is general.
**Architecture:** `SKILL.md` tells Claude how to pick a size. `shrink.py` makes the copy. The repository is both a plugin and its own marketplace.
**Tech stack:** Python 3.8+ standard library, plus Pillow or the macOS tool `sips`. Tests use `unittest`.
**Spec:** `docs/design.md`

## Global constraints

- Python 3.8 compatible. No packages needed on macOS.
- The original file is never written to.
- Any failure tells Claude to open the original.

## Review focus

1. Phone photo stored sideways (EXIF): the copy is upright.
2. Long, narrow screenshot: the short side stays at 200 px or more.
3. Path with spaces and non-Latin letters: works.
4. File outside the project with `--project-only`: refused.
5. Broken or non-image file in a batch: reported, the other files still work.

## Task 1: `skills/image-token-optimizer/scripts/shrink.py` (test: `tests/test_shrink.py`)

Command: `shrink.py [--project-only] [--max 640] [--crop L,T,R,B] [--engine auto|pillow|sips] IMAGE...`
`--crop` takes percentages of the upright image. One output line per image:

- `COPY <path> | 640x480, about 414 tokens (original 4000x3000, about 4740)`
- `ORIGINAL <path> | <reason>`

Functions: `tokens(w, h) -> int`, `shown_size(w, h) -> (w, h)` (what Claude Code shows of the original), `target_size(w, h, longest) -> (w, h)`.

- [x] Write the tests, see them fail, write the script, see them pass with Pillow and with `sips`

## Task 2: `skills/image-token-optimizer/SKILL.md`

- [x] Description that fires for questions about image files; body under 500 words
- [x] Real run: a general question opens a copy, a text question opens the original or a crop

## Task 3: `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`, `README.md`, `LICENSE`

- [x] `claude plugin validate` passes, and an install from the local folder lists the skill

## Task 4: measured test

- [x] Images with known answers, 40 questions, with and without the skill; results in the README
