# AI disclosure (group final version)

## Individual versions

Each member's individual Practice 2 repository has its own AI disclosure. Those versions are
the inputs to this one.

## Group final version

**Tool:** Claude (Anthropic, model Claude Opus 5.5), through Claude Code and the Claude app.

**What the AI did:**
- Cloned and ran all six individual versions on the shared stress-test CSV and summarised the
  differences (the table in `DECISIONS.md`).
- Wrote the two group patches that merge ideas from other versions into Elena's code
  (exclude-all duplicates, `main(argv)` + CLI tests, root `cli.py`, `validate`, `rank`).
- Translated the comments to English, added `pyproject.toml`, moved the tests to pytest
  `tmp_path` and added six tests, including the stress-test regression test.
- Drafted `README.md`, `DESIGN.md`, `DECISIONS.md`, `CODE_WALKTHROUGH.md`, the presentation and
  the demo script.

**What we did and checked ourselves:**
- Each of us wrote and submitted our own version; the ideas being merged are ours.
- We chose the rules (duplicate policy, cleaning, closed lists) after discussing the stress
  test results, and every member can explain the module they present.
- We reran `python -m pytest -q` (38 passed) and the four demo commands on our own laptops and
  compared the numbers with the hand-calculated values in the tests
  (EUR 6200 / 3440 / 2760, housing 2400 / 3440 = 69.77%).

**Verification examples:**
- `2400 / 3440 * 100 = 69.767...` rounds to 69.77, which is what the ranking prints.
- Stress test: EUR expenses 40.50 + 100 + 10 + 12 + 100 + 0.10 + 0.20 = 262.80, matching
  Alejandro's Decimal version.
