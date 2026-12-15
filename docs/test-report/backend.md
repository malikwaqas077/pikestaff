# Test report

14 December 2026, local run on Linux with Python 3.13, against the code at commit 70dfe3c.

| Suite | Result |
|---|---|
| Backend (pytest) | 182 passed, 0 failed |
| Front-end units (Vitest) | 23 passed, 0 failed |
| Browser journeys (Playwright, in Chrome) | 21 passed, 0 failed. Seven of these are axe checks for WCAG 2.2 AA, one for each of seven staff screens |

```text
cd backend && uv run pytest --cov=app --junitxml=../docs/test-report/backend-junit.xml
cd frontend && npm run build && npm test
cd frontend && npm run e2e
```

| Package | Statements | Missed | Cover |
|---|---:|---:|---:|
| app/engine/ (pricing, rules, validation, models) | 1018 | 66 | 94% |
| app/ overall | 3945 | 334 | 92% |

CI requires at least 90% line coverage on `app/engine/`.

The AI tests use fake or stored answers, so they check the validation around the model and say nothing about how accurate a live model is. The axe checks do not cover the Capture page, the customer chat or the contact form. The Windows executable is built in CI and is not exercised by these tests.

`docs/traceability.md` links requirements to tests. A few requirements have no test of their own and are marked "none" there. Front-end tests are marked "named" because only the pytest results are read by the script.
