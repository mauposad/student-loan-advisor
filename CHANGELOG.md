# Changelog

## v0.5

- Repository cleanup: removed unused legacy documents and the out-of-scope corpus files that were
  never indexed; manifests now record `app_version`.
- System prompt identifies the assistant as Student Loan Advisor; citation example uses a
  student-loan chunk ID.
- CI on GitHub Actions: tests, smoke test and re-grading of a committed run.
- README rewritten, with a screenshot of the repayment visual (`docs/`).
- UI: the calculation banner lists every scenario's monthly payment (it showed only the first);
  summary table shows dollar formatting; y-axis label no longer clipped.

## v0.4 — 2026-12-05

- **Rubric applied mechanically**: `grade_evals.py` + `RUBRIC.md`. Invalid/unsupported citations and
  missing required behaviors are FAIL; unreviewed cases are INCOMPLETE, never a pass.
- **Usefulness criterion** (0–2, anchored) added to the rubric.
- Every case has a machine-checkable `checks` block next to its prose `expected_behavior`.
- **Numerical cases without `CALC:`** (`numerical_cases.json`, N1–N5) and a plain-language
  amortization route in `calculator.py` (multiple rates/terms → scenarios).
- Periodic-total route tolerates words between "per month" and "for" (found by N3).
- **Repayment-plan visual** (balance-by-month chart + summary table), with unit and Streamlit
  AppTest coverage, and visual eval cases (V1–V2). Fixed a NaN tail in term comparisons found by V2.
- `run_evals.py` takes several case files and `--out-dir`; records the rendered visual.
- **Raw run outputs committed** under `runs/` (two runs, gpt-5.6-luna).
- `SOURCE_VERIFICATION.md`: method and claim ledger for checking corpus summaries;
  `tests/test_sources.py` enforces provenance.

## v0.3 — 2026-08-31

- Unified the live app and evaluation runner on one shared system prompt (`prompts.py`).
- Moved persistent scope/suitability/escalation policy out of the retrieval corpus.
- Added short conversation history to the live model context.
- Added bounded calculator routing beyond explicit `CALC:`.
- Made the smoke test corpus-independent.
- Added citation auditing and full retrieval/prompt evidence to `run_evals.py`.
- Added reproducibility manifests with model/backend, top-k, prompt hash and corpus fingerprint.
- Added a Streamlit **Reload corpus** control.

## v0.2

- Fixed empty OpenAI base-URL handling.
- Added an OpenAI connectivity test.
