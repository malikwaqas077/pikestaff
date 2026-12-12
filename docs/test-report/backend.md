# Backend test report

11 December 2026, local run on this machine.

```text
cd backend && uv run pytest --cov=app --cov-report=term --junitxml=../docs/test-report/backend-junit.xml
```

137 passed, 0 failures. Run again after the HIS-04 test was given its own ID in the name (the assertions were already there, inside the reopen test).

| Package | Statements | Missed | Cover |
|---|---:|---:|---:|
| app/engine/ (pricing, rules, validation, models) | 1018 | 74 | 93% |
| app/ overall | 2739 | 261 | 90% |

The CI gate is 90% line coverage on `app/engine/`. This run is 93%, checked with `coverage report --include="app/engine/*" --fail-under=90`.

`docs/traceability.md` is generated from these results. Requirements with no test name of their own are CFG-01, QTE-01, QTE-02, QTE-03, and NFR-02 plus NFR-04 to NFR-12. Several of those are covered in behaviour by a test filed under a neighbouring ID (the example quote checks the total and the line sources; the cost chart has a component test). The NFR rows are the README, the Docker image, the executable and the CI workflow rather than a pytest function.

Front-end unit tests and the Playwright journeys were run in the build session earlier the same day (16 unit tests, then 16 end-to-end including axe on every screen). They are not in the JUnit file above, so the traceability report marks them "named".
