# Rules and rates, kept out of the interface

University of Suffolk × Pike Textiles KTP (ref 4856). Waqas Ahmad, December 2026.

This note is the answer to the brief's fifth ask: how configuration and costing rules stay separate from the screen, who changes them, how a change is checked, and what happens when Pike is larger than this prototype. The figures in the prototype are estimates. The past quotes are synthetic.

## What the designer actually does

Sam (the demo designer) fills in a sample-book spec: book type, size, binding, cover, swatches, colourways, number of books, date wanted. The screen does not contain a price formula. Each change is sent to `POST /api/price`, and the total that comes back is what the engine calculated. On the worked example that total is £1,330.55 ex VAT, £26.61 a book.

The breakdown under the total is one line per cost. Each line names the rate or the rule that produced it, and the version of that rate or rule. A designer who disagrees types a new figure and a reason. The original line stays visible. The reason is stored, and later mined for rule suggestions. No AI model sets a price. A model can draft a spec from an email, a call or a form, and the designer has to press Confirm spec before a price appears.

## One function does the pricing

```text
price(spec, rules, rates, as_of, overrides) -> result
```

It lives in `backend/app/engine/pricing.py`. It does not read the database, the clock, or the network. The same four inputs always return the same pennies, which is what makes an old quote reproducible.

Money is `Decimal`. Each line is rounded half up to the penny. The total is the sum of the lines, not a second rounding of the grand total. The condition language is a small JSON Logic interpreter in `backend/app/engine/jsonlogic.py`. Operators are on a whitelist. There is no `eval`.

The run order is fixed:

1. Reject unknown options and combinations the rules disallow.
2. Apply limit rules (distinct swatches, pages per binding, swatch versus page).
3. Split into volumes where a limit says to, and add the extra cover, binding and assembly.
4. Derive weight, then apply the remaining rules.
5. Complexity factor, capped, applied to labour.
6. Materials, labour, machine time, setup.
7. Extra lines the rules add, then lead time, then rush.
8. Designer overrides, then margin (default 35% of base cost, floor 20%), shipping, VAT.

A spec the rules block comes back with no price and a message that names the rule and a way to fix it.

## Where the rules and rates live

The starting data is two YAML files, `backend/app/seed/seed_rules.yaml` and `backend/app/seed/seed_rates.yaml`. The first time the app starts, those files become rule set version 1 and rate set version 1 in SQLite. After that the database is what the engine loads. The YAML remains the export format: an admin can download a version and import it back as a new draft.

A rule is a record: an id such as `R-001`, a JSON Logic condition, a typed effect, and the sentence the designer sees. There are ten effects: `block`, `warn`, `info`, `disallow`, `set_limit`, `set_flags`, `add_complexity`, `labour_multiplier`, `add_line` and `rush_surcharge`. A rate is a key, a number, a unit and an allowed range. `worker_rate` is a rate. "Limit the distinct swatches in a volume" is a rule (`R-001`, effect `set_limit`), and the 40 it uses is the rate `max_swatches_per_book`. The engine splits the set when a limit is passed. Neither is written in the React code.

The rules screen is mainly a condition builder. Alex picks "Binding is Ring" and "Number of books is over 500" from lists, writes the message the designer will see, and saves a draft. The screen turns that into JSON Logic. Nobody is asked to type a condition by hand, though the stored form is still the JSON, so it can be diffed and exported.

Two other routes lead to the same draft. Alex can describe a rule in plain English, or paste notes or upload a recording of a specialist talking. A model proposes the rule in the engine's format. Code then checks it against the options, derived values and rates that exist. A rule that needs a rate nobody has set is flagged, not given an invented number. The engine reads the rule back in plain English before Alex accepts it. An accepted rule is still only a draft.

## Versions, and a second person

A live version is not edited in place. Alex saves a draft. Drafts do not change any price. He then runs the impact check, which re-prices every saved quote against the draft and lists how many totals move, the shift in value, the biggest movers, and any golden quotes that would change. Golden quotes are the ten reference quotes, shown under a warning of their own.

Jo, a different user, approves or rejects. The author of the draft cannot approve it. A rejection needs a reason, and the live set stays as it was. On approval the new version becomes the one `price()` loads for new quotes. Old quotes keep the version numbers they were saved with. Reopening one recalculates with those versions, so the total does not move. Pricing it again on purpose uses the live versions, and the total moves by whatever the approved change did.

Quotes have a similar check. If a quote looks unusual against past quotes, its margin is under 25%, or overrides move it by more than 10%, someone other than its author has to approve it before it can be issued. The two percentages are rates, so they are versioned and approved like any other. Editing an approved quote voids the approval.

The audit log is append-only. It records the draft, the submission, the approval or rejection, and every override.

In this prototype the three people are a menu: Sam the designer, Alex the rules admin, Jo the approver. There are no passwords. At Pike the same split would be real accounts. The person who owns the rates is commercial or operations. The open questions at the end are written for Jess Mckee, Commercial Director.

Designers do not edit rules. They override a price and say why. Those overrides are how the rule set is meant to improve. A miner groups them by cover, binding, eco build, edge, swatch band and customer. A pattern becomes a suggestion when there are at least five overrides and at least 70% go the same way. The suggested adjustment is the median of those overrides. A language model may reword the explanation. It does not choose the number or the condition. Turning the suggestion into a rule creates a draft, which then takes the same impact check and the same second-person approval as a rate change.

Finished jobs give a second source of evidence. Staff record the actual labour, machine time, fabric and waste on an accepted quote. When at least five similar jobs miss the estimate, 70% of them in the same direction, with a median gap of 3% or more, the app suggests a change to the stage time. That is a draft as well.

## How a change is tested before it goes live

The impact report is the check against history. On top of that, ten golden quotes are fixtures in `backend/app/seed/golden/`. Each stores the spec, the versions and the total to the penny. The three-piece suite example is one of them, and its total is also checked against a separate line-by-line calculation that does not use the engine. If a draft would move a golden quote, the approval page says so before the Approve button.

Property tests sit under the examples. More books never raise the price per book, before shipping. Adding a colourway never lowers the total. A blocked spec has no price. The same spec priced twice is the same result. CI fails the build if line coverage on `app/engine/` falls under 90%. It was 94% on the run of 14 December.

Invalid rule files are refused before they can be saved: unknown operator, unknown variable, wrong type, missing message, two limits that contradict, volume breaks that overlap, a rate outside its range, a margin floor set above the default margin.

## When this is no longer a prototype

The engine already takes rules and rates as arguments. It does not know that they came from SQLite. Pointing `PIKE_DB_URL` at PostgreSQL, and running the Alembic migration there, leaves `price()` as it is.

The live set is small enough to keep in memory and drop when an approval is written. A later scheduling module, or the anomaly checks from the rest of the KTP, can call the same function without going through this screen. That is the "one knowledge base" step. The quote UI is only one client.

Sign-in would replace the demo menu with Microsoft 365, and the three roles would become groups. An accounts package or an ERP would take the JSON export, which is a stable schema for that purpose, or call the REST API. OpenAPI is served at `/docs`.

If Pike later wanted a heavier rules product, the piece to replace is the interpreter. The screens already talk in conditions, effects and messages. The stored JSON Logic could be generated into a DMN table, or into something like Drools, without the designer learning a new form.

## Questions to confirm with Pike

These are built into the seed data. They are estimates, and they are all editable on the rates and rules screens.

| # | What the prototype assumes | What to ask |
|---|---|---|
| A1 | Fabric can be customer-supplied (no material cost, a handling charge) or Pike-sourced | How often do customers supply cloth, and how is it charged? |
| A2 | A book holds at most 40 distinct swatches, and the set splits into volumes above that | What are the real limits by book type and binding? |
| A3 | Labour and machine time are per swatch and per book, by production stage | Which stages exist on the floor, and are times written down today? |
| A4 | Margin is a markup on base cost, default 35%, floor 20% | Is margin set per customer, per product or per job? |
| A5 | Lead time is 10 working days, plus production time, plus 2 days dispatch, plus 5 if a mock-up is needed | How is the queue planned today? |
| A6 | Eco build means PVC-free and glue-free, with stitched or screw-post binding | Which eco options do customers actually ask for? |
| A7 | A quote is valid for 30 days | What validity do you use now? |
| A8 | Specialists override prices often enough that the overrides are worth mining | How often does a quoted price change, and why? |
| A9 | Every past quote in the demo is synthetic, from a fixed seed | Which real figures could the KTP use for calibration? |
