# Tasks: brief-feedback
## 1. Tests first (red; paste failures)
- [x] 1.1 `tests/test_llm_api.py`: brief to-do tick; decision feedback set/clear; errors 404/409/422; foreign Origin refused.
- [x] 1.2 `tests/test_llm_schemas.py`: stored schema accepts `feedback`; model schema has none.
- [x] 1.3 `tests/test_llm_markdown.py` + golden: wrong decision omitted + note line.
- [x] 1.4 `tests/test_compare_counts.py`: `marked_wrong`.
- [x] 1.5 `tests/js/outputs.test.mjs` (DOM not tested, helpers only): ✓/✗ buttons, toggle-off, brief checkbox.
## 2. Implement (green)
- [x] 2.1 API + schema. 2.2 Markdown + compare. 2.3 Page. 2.4 `make test` once.
## 3. Prove (orchestrator)
- [x] 3.1 Browser check as in Verification.
## 4. Close (orchestrator)
- [x] 4.1 validate, archive, commit.
