# PikeQuote interview demonstrations

From the repository root on `interview/next-demos`, run `./scripts/interview.sh`. Open [PikeQuote](http://127.0.0.1:8515/) in a browser on the same machine. The script builds the web app, serves it from FastAPI and keeps the demo database under the user data directory in `pikequote-interview`. Stop with Ctrl+C. The installed dependencies and bundled models work offline. A fresh install needs uv, Node 22 and access to the dependencies. No live credentials are needed. Demo roles are simulated. Keep this on loopback with synthetic data.

## A three-minute walkthrough

Start as Sam in **Quote**. A customer needs 50 fabric sample books. The rules price the job at £1,330.55 before VAT. Open **Five closest jobs**. Use **Test a broken rate**. A temporary £100 hourly rate puts the same job at £2,772.76, more than double the historical estimate of £1,351.43. Nothing has changed in the live rates. Try 5,000 books to show why an unfamiliar order needs a person to review it.

Open **KTP demos → Staff review**. Let a specialist challenge the allowance for pinking. The 15% proposal takes the example to £1,371.98. Click **Not quite**, type “Use 12% instead” and check the recalculation. An explicit whole percentage updates the preview. Other free text goes into Audit for Alex. Staff decisions are recorded. As Alex, accepting the sentence creates a draft with a worked example and impact report. Jo can approve after Alex submits.

Switch to Alex in **Learn from jobs**. The tree finds a planted 15% overrun in 51 pinked and eight bound-edge cases. Ask the panel which group deserves a follow-up. The smaller group cannot be proposed. The larger group creates a warning for staff. It does not automatically change any pricing allowance.

Close by asking Pike which corrections their estimators repeat most often. Ask Suffolk how they would test whether those suggestions reduce quoting time and estimated versus actual labour error on fresh jobs.

## Other screens for questions

| Panel | What to try |
|---|---|
| Suggested rules | Inspect the linked decisions for velvet and tight lead times. The 18 added examples are synthetic. The grouping checks four material, binding, finish and urgency patterns against reason keywords. At least 80% must agree within 2.5 percentage points of the median. Total-price adjustments are evidence for a proposed labour allowance. Check the different financial impact before adopting it. Dismissals and drafted groups remain suppressed in this database. |
| Rule checks | Compare the bound-edge allowance with R-009d. The installed rule uses 10%, so 10% duplicates it and 20% conflicts. Open the conflict as a draft, keep the preferred rule, then inspect the impact. A conflict blocks submission and approval. TF-IDF retrieves three neighbours. The second verdict is advisory. Deterministic overlap uses bounded samples on matching fields and can miss complex expressions. |
| Benchmark | Run standard and weak prompts. Replay scores 7/8 on the standard cases and finds 3/8 with the shorter prompt. Inspect 07-call. These are stored demonstrations of the scoring method. They give no estimate of a live provider’s performance. Results are retained by provider, model and prompt. |
| Provider | Test before saving. Replay is the default. Local uses PIKE_OLLAMA_URL (default http://127.0.0.1:11434) and PIKE_OLLAMA_MODEL (default qwen2.5:7b-instruct). Use a designated private server if the demo machine lacks RAM. A failed connection test reports replay fallback. Cloud needs ANTHROPIC_API_KEY and sends text to Anthropic. Saving affects all users in this one-process demo and persists across restarts. Live audio requires cloud mode and separate transcription credentials. |
| Scheduling | The prototype treats ten saved synthetic quotes as open orders with simulated deadlines. Add an eleventh urgent job. Compare binding finish times, late jobs and the shift boundary. Step times use the longer of the machine and worker hours from the saved priced lines, rounded up to minutes. Each station has one operator. CP-SAT has two seconds to minimise late jobs then summed completion times. The labelled fallback orders by deadline and makes no optimality claim. |

The Rates page contains the 30% price gap and minimum five cases. Edit in draft and use the normal approval process. Everything here uses synthetic data. The offline forest was fitted on 210 seeded jobs including the example. Its displayed range is the spread between the fifth lowest and fifth highest tree predictions, not a confidence interval. Novelty uses Isolation Forest and a guard for book counts above the training maximum. Material is approximated by the final word of the first fabric name. Before deployment, validate on unseen jobs with verified material identifiers.

## Reproduce locally

From `backend`, after `uv sync --frozen`, install the optional solver with `uv pip install -r requirements-scheduling.txt`. Use the virtual environment directly afterwards to retain the optional dependency. CI also exercises the solver with the package installed.

```sh
.venv/bin/python -m pytest tests/test_lab.py -s
.venv/bin/python -m app.services.evaluation --database sqlite://
.venv/bin/python -m app.services.evaluation --database sqlite:// --weak
PYTHONPATH=. .venv/bin/python tools/export_seed.py > /tmp/pike-rows.json
uv run --no-project --python 3.11 --with scikit-learn==1.9.1 python tools/train.py < /tmp/pike-rows.json > /tmp/pike-model.json
cmp /tmp/pike-model.json app/seed/learned.json
```

The CLI examples use disposable in-memory databases. Run the benchmark in the browser to retain results. From `frontend` run `npm test`, `npm run build` and `npm run e2e` with Playwright Chromium installed. The mobile review includes axe checks.
