# Pikestaff

> **Interview branch** · Run `./scripts/interview.sh` for the [eight additional demos](docs/interview-demos.md). The hosted links below refer to the core submission. This branch defaults to offline replay. Alex can change the provider in KTP demos.
**A quote builder for Pike Textiles sample books.** The name comes from "plain as a pikestaff": every price it gives can be traced, line by line, to a rate or a rule.

Built by Waqas Ahmad as the technical task for the University of Suffolk × Pike Textiles Knowledge Transfer Partnership (ref 4856).

| | |
|---|---|
| **Live app (staff)** | <https://waqas-thinkcentre-m91p.tail92ae0.ts.net/pikequote/> |
| **Guided demo** | <https://waqas-thinkcentre-m91p.tail92ae0.ts.net/pikequote/demo> |
| **Customer chat** | <https://waqas-thinkcentre-m91p.tail92ae0.ts.net/pikequote/chat> |
| **Customer enquiry form** | <https://waqas-thinkcentre-m91p.tail92ae0.ts.net/pikequote/contact> |

> All costs are estimates and all data is synthetic: about 200 past quotes plus 10 hand-checked reference quotes. No real customer appears anywhere. The Pike Textiles name and logo belong to Pike Textiles and are used only for this interview prototype.

![Pikestaff quote screen, with the worked example priced](docs/screenshot-configure.png)

## The problem it solves

Quoting a sample book today depends on a few experienced people remembering how long things take, which fabrics cause trouble and what a fair margin is. Pikestaff turns that knowledge into **versioned rules and rates** that a deterministic engine applies the same way every time. Staff see where every line of a price came from. Changing a rule is a reviewed change, not an edit to code.

The worked example loads on the first screen: a three-piece suite sample book, 50 books, 24 colourways. The engine prices it at **£1,330.55 ex VAT** (£26.61 a book).

## What it does

| Area | What you can do |
|---|---|
| **Quote** | Configure a book (type, size, swatches, fabrics, cover, binding, finish) and see it re-priced instantly, with a line-by-line breakdown, lead time, margin and the rules that fired. Issue a numbered quote with customer and internal PDFs. |
| **Fix it for me** | When an order is impossible (an A5 book with a 200 × 300 mm swatch, say), the engine offers up to three checked alternatives, plus the cheapest valid version of the book. |
| **Enquiry intake** | Paste an email, upload a phone call or take a website form. AI drafts the specification, marks what it is unsure of, and nothing is priced until a person confirms it. |
| **Customer chat** | A guided chat for customers, with a button for every answer. It checks the order against the rules as it goes and never gives a price. Submissions arrive as draft quotes for staff. |
| **New requests** | A live counter in the staff header for website chats and enquiries, with review tracking in the audit log. |
| **Rules and rates** | Kept as data, not code. Every change is a draft with an impact report (how many saved quotes would move) and needs approval from someone other than its author. Old quotes keep the version they were priced with. |
| **Describe a rule** | Type a rule in plain English. AI drafts it in the engine's format, the engine reads it back and tries it on every saved quote, and the admin confirms, corrects or discards it. |
| **Capture knowledge** | Turn a recorded conversation with a specialist into proposed rules, each quoting the sentence it came from. |
| **Approvals** | Quotes with a low margin or a large manual change wait for a second person. |
| **Insights** | Compare quoted against actual labour and materials on finished jobs, and turn consistent gaps into a proposed rate change. |
| **Audit** | Every decision, override, approval and AI step is recorded, with the user and, for AI, the model and prompt version. |

<table>
<tr>
<td width="50%"><img src="docs/screenshot-chat.png" alt="Customer chat with a button for every answer"><br><sub>Customer chat: buttons for every answer, a live summary, and no prices.</sub></td>
<td width="50%"><img src="docs/screenshot-describe-rule.png" alt="A rule described in plain English, drafted by AI and read back by the engine"><br><sub>Describe a rule: the engine reads the AI's draft back in plain English before anyone accepts it.</sub></td>
</tr>
</table>

## How AI is used, and where it is not

- **AI never sets a price.** Only the rules engine calculates totals. Chat replies that mention money are replaced by a scripted line.
- **AI suggests, a person decides.** Enquiry fields, transcripts and proposed rules are all drafts until someone accepts them.
- **Every AI output is checked** against a schema and the live options and rates. Anything invalid is shown with the reason, not guessed.
- **Every AI step is audited** with the model and prompt version.
- **It works without AI.** With no API key the app still prices, saves, exports and runs the chat. Demos fall back to recorded answers, labelled as replays.

## Quick start

```bash
./scripts/build_frontend.sh          # npm ci, vite build, copies into backend/app/static
cd backend
uv sync --frozen
uv run uvicorn app.main:app_factory --factory --host 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000>. The database is created and seeded on first run. Docker and a Windows executable are covered under [Run it](#run-it).

The three demo users are a menu in the header, not accounts:

| Menu | Role |
|---|---|
| Sam (designer) | Price, override, save, export |
| Alex (rules admin) | Draft a rate or rule change |
| Jo (approver) | Approve or reject someone else's draft |

Live AI needs `ANTHROPIC_API_KEY` in the environment. The tests never call the live API. They use a fake client, or a replay file switched on with `PIKE_LLM=replay`.

## Tech stack

- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2, SQLite, Alembic, Pydantic, ReportLab for PDFs. Rules are JSON Logic stored as YAML.
- **Frontend:** React 19, TypeScript, Vite, Tailwind CSS 4, TanStack Query.
- **AI:** Anthropic Claude for intake, chat wording and rule drafting; optional OpenAI Whisper for call transcription.
- **Quality:** pytest, ruff, mypy, Vitest, Playwright with axe accessibility checks (WCAG 2.2 AA), GitHub Actions CI.

## Five-minute walkthrough

The [guided demo](https://waqas-thinkcentre-m91p.tail92ae0.ts.net/pikequote/demo) covers a sampling note, two velvet weights and labour on completed jobs. Its **Open this configuration in Quote** button carries the chosen weight into the form. Nothing is saved until you save. Or follow these steps:

1. Open the app as Sam. The example is already on the form, and the total reads £1,330.55. The strip above the breakdown shows the derived quantities (swatches, volumes, weight).
2. Change the number of books. The total moves. Open "How the price is built" and read a labour line: it names `worker_rate` and the rate-set version.
3. Press **Override total**. Leave the reason empty and it refuses. Pick a reason category, write a sentence, apply it. The new total shows, and the original is still listed.
4. Remove the override for this example and press **Issue quote**. The heading gains a quote number. **Customer PDF** and the internal PDF both open. History (search "Marlow") shows the synthetic book.
5. Switch to Alex and open Rates. Change the worker rate, write a note, **Save as draft**, then **Review impact and submit**. The page lists how many saved quotes would move, and any golden quotes that change, before **Submit for approval**. The Approve button stays disabled for Alex.
6. Switch to Jo and press **Approve and make live**. New quotes use the new rate. Open the quote you issued in step 4 and it still shows the old total, because it stored the rate-set version it was priced with.
7. As Sam, **Start from an enquiry → Email**, pick the clear sample, **Draft the spec**. Fields the model is unsure about are marked. Nothing is priced until **Confirm spec**.

## Architecture

```
enquiry (email, call, form, chat)
  → AI extraction (spec fields only, schema-checked, unknown values dropped)
  → staff check (designer confirms every field)
  → rules engine (the only source of prices)
  → unusual-order check (statistics on past quotes, no model)
  → approval if flagged (second person, decision voided if the quote changes)
  → issue
  → actuals recorded on the accepted job
  → suggestions (quote vs actual, override mining, specialist transcripts)
  → draft rule or rate change → impact report → approval by someone other than the author
```

AI only ever produces a draft: spec fields from an enquiry, a transcript from a recording, or a rule proposal from a specialist's words. Each output is validated against the live options and rates, and anything invalid is shown with the reason, not guessed. A person accepts it before it has any effect. Every step writes to the audit log with the user, the change, and, for AI steps, the model and prompt version.

Chat collects the same specification through guided questions. The engine checks feasibility before submission. A confirmed request appears in History as a draft. Staff check materials and delivery before issuing it. Only the pricing engine calculates totals. The audit log records decisions, actuals and model activity. Saved quotes keep their original rule and rate versions.

## Try the workflows

Use fictional information throughout. These customer pages are part of a demo with switchable roles. Keep it on a trusted network. Real customer access would require separate authentication and access controls for staff data.

1. **Flagged quotes.** As Sam, increase the example total by 20% and give a reason. Select **Send for approval**. Jo can review reasons and similar orders in **Approvals → Quotes waiting**, then approve, reject or send back with a comment. Sam can issue after approval. An edit invalidates the decision. The initial thresholds are a markup below 25% or a price change above 10%. Alex can propose new thresholds in Rates.
2. **Capture knowledge.** As Alex, open **Capture knowledge** and choose one of the two synthetic conversations (**Sampling room: heavy fabrics** or **Production planner: rush jobs**). You can also paste notes, load a text file, or transcribe an MP3, M4A or WAV up to 24 MB. The transcript shows a timestamp for each line. **Propose rules** returns draft rules, each quoting the exact sentence it came from and when it was said, with **Play from here** for uploaded recordings. Each demo includes one suggestion that needs a rate or option that doesn't exist yet. It is flagged with the reason and can't be accepted until fixed. Edit the rule JSON if needed, accept or reject every proposal, then save. Accepted rules become a draft rule set, which goes through the usual impact check and needs Jo's approval before it is live. Numeric effects must refer to known rates or derived values; new rates go through Rates. Without an AI key, the two demos replay a stored answer, labelled as replay, that passes through the same checks. Free text then reports that AI is unavailable.
3. **Start from an enquiry.** Choose Email, Phone call or Contact form. For an offline call, download and upload the synthetic WAV. For a form, open `#/contact`, try a synthetic enquiry and send it, then refresh the staff inbox. **Draft the spec** shows uncertain and missing details. Confirm before pricing. The original is linked on save. **Attach and enter manually** works for arbitrary text without AI. Recordings are processed without saving the audio in the database.
4. **Quote vs actual.** Filter History to accepted jobs and open one. Record labour and machine minutes, fabric metres, waste percentage and finish date. In Insights, compare groups with at least five jobs, 70% consistency and 3% median variance. Seeded pinked and bound-edge jobs have a 15% labour overrun. Alex can propose a stage-time change for a consistent edge finish. The calculation attributes the median excess minutes per swatch to edging after adjusting for complexity. Check that assumption and the impact before approval.
5. **Fix it for me.** Try an A5 book with a 200 × 300 mm swatch. The engine verifies up to three displayed alternatives, ranked by changed fields and then price. Applying one resets manual overrides. **Cheapest valid version** searches catalogue book and swatch sizes, covers, bindings, edge finishes and automatic page density. The engine calculates volume splits. Quantity, fabric selection and eco requirements stay fixed. An infeasible deadline can move to a later working day.
6. **Customer chat.** Open `#/chat`. Every question offers buttons, and the customer can also type in their own words. The chat asks:
   - book type, quantity (from the minimum run), page size and swatch size
   - how many fabrics, then for each fabric its kind and number of colourways
   - fabric weight and who supplies the fabric
   - edge finish, eco build, cover and cover branding ("Not sure, please advise" is offered for each finishing question)
   - the date, with quick picks and a date picker
   - delivery, and the postcode unless the books are collected
   - name, company, email and any notes

   A progress bar and a live summary show where the customer is. The rules decide every step. The order is checked against them as soon as the specification is complete, so a blocked order offers "fix it for me" alternatives before the contact questions, or a "Talk to a person" button if no alternative works. With an API key, a fast model (`PIKE_CHAT_MODEL`, default `claude-haiku-5-5`) pulls details out of free text through the same schema-checked intake as email, and rewords each decided step as a natural reply. A reply that mentions money, or a number the customer did not give, is replaced by the scripted line. Pricing questions are declined, and any details in the same message are kept. No customer chat response includes a price. The draft is priced as customer-supplied fabric at an assumed weight. The notes tell staff about anything left to them: Pike-sourced fabric, "advise" answers, and the contact details. **Talk to a person** sends the conversation to the staff inbox. The chat has its own rate limit (`PIKE_CHAT_PER_HOUR`, `PIKE_CHAT_PER_DAY`). Without a key, or over the limit, the same buttons and questions still work.

7. **New requests.** Every chat submission and contact-form or "talk to a person" message counts as a new request. Staff see the count in the header (and in the browser tab title). It refreshes every 15 seconds. The list opens the draft quote, or starts a quote from a message. The quote page shows a "New request" banner with **Mark as reviewed**, which records who reviewed it and when, in the audit log. A chat request also leaves the count once its quote moves past draft. History has a **From the website** filter, and those quotes carry a badge.

8. **Describe a rule in plain English.** As Alex, open **Rules** and type what should happen, for example "Waterfalls can't be made in A3, block them", or pick one of the two examples. The AI drafts one rule in the engine's format, using only fields, options, derived values and rates that exist. The page shows the rule as the engine reads it (generated from the rule itself, not the AI's wording), the AI's explanation and assumptions, and anything missing, such as a new rate. It also prices every saved quote with and without the rule, and lists how many it would apply to, block or re-price. **Yes, this is right** opens the normal rule editor for a final check. **Not quite, change it** takes a correction and redrafts, keeping the rule id. A number that changes a price must refer to an existing rate, so "add a £25 fee" is flagged as needing a new rate instead of putting £25 in the rule. An accepted rule joins the unsaved draft, then goes through the impact check and Jo's approval like any other change. Each draft is logged in the audit with the model and prompt version. Without a key, the two examples replay stored answers.

For the hosted base path, use `/pikequote/contact` and `/pikequote/chat`. The offline demo uses prerecorded responses for exact samples and guided chat for other input. Live text extraction sends the submitted text to Anthropic. Live speech transcription sends the recording to OpenAI. Only enable those services for material you have permission to share.

### Existing databases

Back up the database before upgrading. With a database already managed by Alembic, run `uv run alembic upgrade head` from `backend` against the configured database before startup. Unversioned SQLite demos gain the missing approval column and new tables on startup. Older live rates stay intact. In Approvals, submit the seeded threshold draft as Alex and approve as Jo to enable the new thresholds. Existing unusual-order checks still apply before those thresholds are live. A fresh demo includes two waiting quotes and active thresholds.

## Run it

### Windows executable

`PikeQuote.exe` is built by the `windows-exe` job in `.github/workflows/ci.yml`, on a Windows runner, because a one-file Windows binary has to be built on Windows. Double-click it. It copies a seeded database into `%LOCALAPPDATA%\PikeQuote` on first run and opens `http://127.0.0.1:8000`. Close the console window to stop it.

A Linux one-file build of the same launcher is `dist/PikeQuote` in a local build. It is not in git (`dist/` is ignored). It uses `~/.pikequote` for its data.

### Docker

```bash
docker build -t pikequote .
docker run --rm -p 8000:8000 -e ANTHROPIC_API_KEY pikequote
```

Then open <http://localhost:8000>. The image does not contain a key. Pass one at run time if you want email intake.

### From source

Needs Python 3.12 (uv) and Node 22. Follow [Quick start](#quick-start). API docs are at <http://127.0.0.1:8000/docs>.

Useful environment variables:

| Variable | Meaning |
|---|---|
| `PIKE_DATA_DIR` | Where the SQLite file goes |
| `PIKE_DB_URL` | Override the database URL |
| `PIKE_BASE_PATH` | Mount the whole app under a path, for a reverse proxy (`/pikequote` on the live copy) |
| `PIKE_LLM` | `replay` uses canned extractions so intake works with no key |
| `ANTHROPIC_API_KEY` | Live text extraction and knowledge capture |
| `PIKE_LLM_MODEL` | Anthropic model available to your account |
| `OPENAI_API_KEY` | Optional live speech transcription with Whisper |
| `PIKE_AI_PER_HOUR` | Cap on intake calls per IP (default 10) |
| `PIKE_CHAT_MODEL` | Model for chat wording (default `claude-haiku-5-5`) |
| `PIKE_CHAT_PER_HOUR`, `PIKE_CHAT_PER_DAY` | Caps on live chat calls (default 60 and 400) |

## Where the rules and rates are

Starting data: `backend/app/seed/seed_rules.yaml` and `backend/app/seed/seed_rates.yaml`. On first launch they become version 1 in the database. After that, change them in the app (Rates and Rules), as a draft, and have a second person approve. Export and import are on the admin screens. The design of that split is [docs/design-note.md](docs/design-note.md).

## Tests

```bash
(cd backend && uv sync --frozen && uv run pytest --cov=app --cov-report=term)
(cd frontend && npm ci && npm run build && npm test)
(cd frontend && npx playwright install chromium && npm run e2e)
```

The Vitest integration tests start FastAPI with a temporary SQLite database through the backend virtual environment. They exercise the React screens without a listening server. Playwright uses its own seeded server. No live AI keys are required.

CI (lint, types, backend coverage with a 90% gate on `app/engine/`, Vitest, Playwright, axe, Docker, Windows exe) is `.github/workflows/ci.yml`. 
`scripts/trace.py` writes [docs/traceability.md](docs/traceability.md) from the requirement IDs in the test names. The previous test report is in [docs/test-report/](docs/test-report/).

## Documents

- [Requirements](docs/requirements.md) ([PDF](docs/requirements.pdf))
- [Design note](docs/design-note.md) ([PDF](docs/design-note.pdf))
- [Architecture](docs/architecture.png) and [one quote, end to end](docs/quote-dataflow.png). Sources are the `.dot` files next to them.
- [Wireframes](docs/ui-sketches/)
- [Traceability](docs/traceability.md)
- [AI disclosure](docs/ai-disclosure.md) and the [prompt log](docs/prompts/)

## Layout

```text
backend/app/engine/     pricing, JSON Logic, validation. No database calls.
backend/app/services/   quotes, versions, impact, intake, chat, rule drafting, PDF
backend/app/api/        REST
backend/app/seed/       starting rules, rates, golden quotes, sample emails
frontend/src/           React screens. No pricing arithmetic.
docs/                   requirements, design note, diagrams, AI disclosure, prompt log
```
