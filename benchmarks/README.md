# Benchmarks

Numbers to check before and after touching the scoring code.

```bash
python benchmarks/run.py --check    # scores and consistency; fails if anything moved
python benchmarks/memory.py         # memory of the running app (Linux only)
```

## What is in here

Each folder in `cases/` is one job: `posting.txt`, `resume_strong.txt` (a good fit) and `resume_partial.txt` (someone with a little overlap). You can upload any of them in the app and should see the score in `expected_scores.json`. Twelve of them also have `letter_strong.txt` (specific, with examples) and `letter_weak.txt` (on topic, but only claims). `letters/` has one letter that could go to any employer and one unfilled template. Everyone in them is made up.

- `tune-*` cases were used while building the engine.
- `holdout-*` cases were written before the engine and only used to check it. Keep it that way: if you tune against them, write new ones.

`run.py` reports four things:

1. **Accuracy.** Every resume is scored against every posting. The strong resume should come first, then the partial one, then people from other fields.
2. **Consistency.** The same resume and posting are changed in ways that should not matter (benefits text added, bullets reordered, saved as PDF or DOCX, and so on). The table shows how many points the score moved.
3. **Cover letters.** The strong letter should beat the weak one by a wide margin. Generic letters, templates and letters for other jobs should score low. Drift works like the consistency table and should be 0.
4. **Real postings.** Optional. `skillspan/` has resumes written for six real postings from [SkillSpan](https://github.com/kris927b/SkillSpan). The postings are not copied here:

   ```bash
   git clone --depth 1 https://github.com/kris927b/SkillSpan ../SkillSpan
   python benchmarks/run.py --skillspan ../SkillSpan
   ```

## Changing the scores on purpose

Bump `ENGINE_VERSION` in `analyzer.py`, run `python benchmarks/run.py --write`, and commit the new `expected_scores.json` with your change so the difference shows up in review.

## Adding a case

Make a folder in `cases/` with the three files, then run `--write`. Use made-up people and postings you wrote yourself.

## Memory

`memory.py` starts Gunicorn, uploads files, and adds up what the worker and master use. Pass `--docx` and `--pdf` to use your own files. A 64-bit Python needs quite a bit more than the 32-bit one on a Raspberry Pi 2B, so only compare numbers from the same machine.
