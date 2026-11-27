# Tasks: ask-meeting
## 1. Tests first (red; paste failures)
- [ ] 1.1 `tests/test_ask_retrieval.py` (windows, BM25, merge). 1.2 answer validation + quotes (fake LM Studio).
- [ ] 1.3 migration 0011 + whitelists. 1.4 API + job. 1.5 page/JS.
## 2. Implement (green)
- [ ] 2.1 retrieval. 2.2 step + prompt. 2.3 migration (TEST db only) + API. 2.4 page. 2.5 `make test` once.
## 3. Prove (orchestrator)
- [ ] 3.1 Migration on the app db, 6 real questions on `meeting-A`.
## 4. Close (orchestrator)
- [ ] 4.1 validate, archive, commit.
