# Pikestaff: requirements

University of Suffolk × Pike Textiles KTP (ref 4856), technical task. Prepared by Waqas Ahmad, December 2026.

Pikestaff is the prototype's name; early versions were called Pike Quote Builder. Sections 6 to 8 are the requirements it was first built against on 11 December. Section 7a lists the requirements added on 12 December, after the core was working. Every requirement has an ID; most tests are named after the IDs (for example `test_PRC_08_margin_floor`), the section 7a tests are linked by a table in `scripts/trace.py`, and [traceability.md](traceability.md) is generated from the test results, so each line below can be followed to the tests that prove it.

Priorities use MoSCoW: **Must**, **Should**, **Could**. All of them, Musts, Shoulds and Coulds, are built in this prototype.

## 1. The brief

> A customer has asked Pike Textiles to quote for a set of swatches to form a sample book for the upholstery of a three-piece suite of furniture. Using a web-based application, the Pike designer should be able to specify the materials, the number and variety of colours for the set of swatches, the number of sample books, date required, and any other requirements. The system should then calculate a cost for the order based on materials, volume and complexity of the job, including worker and machine time. The system should then issue a proposed quote adding a suitable margin to the base price and shipping cost.

The brief also asks that configuration and costing **rules** (for example, a limit on distinct swatches per book) and costing **data** (for example, material prices) are kept separate from the interface, and that the design says how this works at scale. That is covered in [design-note.md](design-note.md).

## 2. Users

| Role | Who at Pike (likely) | What they do in the app |
|---|---|---|
| Designer | Sampling specialists, sales team | Build a spec, get a suggested quote, override with a reason, save and export it |
| Rules admin | Commercial or Operations Director | Change rates and rule limits, propose rule changes, view the impact on past quotes |
| Approver | A second admin | Approve or reject a proposed rule or rate change before it goes live |

It is an internal tool for Pike staff, not a customer portal. In the prototype the three roles are demo users chosen from a menu; they are not real logins.

## 3. Design principles

1. **AI suggests, rules decide, the designer approves.** Prices come only from the deterministic pricing engine. AI never produces or changes a price.
2. **Every number is explainable.** Each quote line shows the rule or rate (and its version) that produced it.
3. **Rules and rates are data, not code.** They live in the database, are versioned, and are edited through admin screens. The UI holds no pricing logic.
4. **Quotes are reproducible.** A saved quote records the exact rule set and rate set versions it used; reopening it gives the same price.
5. **The specialist stays in charge.** Any figure can be overridden, with a required reason that is logged and later mined for rule improvements.
6. **Pike's vocabulary.** Book types, edge finishes, bookcloth, colourways and production stages.
7. **Fail safe.** If the AI service is unavailable, everything else still works.

## 4. Scope

**In scope (built):** configure, price and quote screen; pricing engine with rules and rates as versioned data; breakdown with rule traceability; overrides with reasons; history, reopen, reproduce, PDF; admin screens for rates and rules with validation; approval workflow and roles; impact check against saved quotes; AI email-to-spec intake; unusual-order flags; rule suggestions from overrides; similar past quotes; JSON export and a documented REST API. Added on 12 December: approval of flagged quotes, phone and contact-form intake, customer chat, knowledge capture, rules described in plain English, quoted against actual costs, and valid alternatives for blocked orders.

**Out of scope (discussed in the design note):** ERP or accounts integration, a customer portal with accounts and order tracking (the chat and contact form only send a request), production-grade authentication (SSO), trained machine-learning models (there is no real Pike data to train on), shop-floor scheduling.

## 5. What a quote is

A quote is for a run of identical sample books. Each book holds one swatch per fabric colourway, mounted on pages. The worked example is an upholstery range for a three-piece suite: a main fabric, a contrast fabric and a cushion fabric, each in several colourways.

| Input | Type | Options or rule | Default |
|---|---|---|---|
| Customer name, reference, postcode | text | name required | |
| Date required | date | checked against the calculated lead time | today + 21 days |
| Number of books | integer | 1 to 10,000; minimum order per book type from the rules | 50 |
| Book type | select | Swatch book (bound), Ring binder, Hanger card, Waterfall | Swatch book |
| Book size | select | A5, A4, A3, Custom (width × height) | A4 |
| Swatch size | select | 75×75, 100×100, 150×150, 200×300 mm | 100×100 |
| Swatches per page | integer | derived from page and swatch size; can be set lower | derived |
| Edge finish | select | Straight cut, Pinked, Overlocked, Bound edge | Pinked |
| Cover | select | Printed board, Bookcloth wrapped, Sustainable bookcloth, PVC-coated | Bookcloth wrapped |
| Binding | select | Screw post, Ring, Wire-O, Stitched (glue-free) | Screw post |
| Eco build | toggle | PVC-free and glue-free; restricts cover and binding | off |
| Cover graphics | select | None, Foil block (1 colour), Full-colour print | Foil block |
| Swatch labels, Mock-up | toggles | | on, off |
| Fabric lines | repeating | name, use, composition, weight (gsm), roll width (cm), supply (Pike or customer), price per metre, colourways | 3 lines |
| Shipping | select | Collection, UK courier, UK pallet, EU courier, Rest of world | UK courier |

The engine derives: distinct swatches per book, swatches per page, pages per book, volumes per set, total swatches, fabric metres per fabric (with wastage), weight, lead time.

## 6. Functional requirements


### Configure (CFG)

| ID | Requirement | Priority | Acceptance criteria |
|---|---|---|---|
| CFG-01 | Designer enters customer, date required, book count and all book options from the input table | Must | All fields present, labelled in Pike terms, with sensible defaults |
| CFG-02 | Designer adds, edits and removes fabric lines, each with one or more named colourways | Must | At least one line required; colourway count updates live |
| CFG-03 | Form options come from the live rule set, not hard-coded lists | Must | Adding an option in the admin screen makes it appear on the form without a code change |
| CFG-04 | Invalid combinations are blocked with a plain-English reason (e.g. Eco build disables PVC-coated cover and glue binding) | Must | Error names the rule ID and explains the fix |
| CFG-05 | Derived quantities (distinct swatches, pages, volumes, fabric metres) update live as the designer types | Must | Updates within 300 ms of a change |
| CFG-06 | "Load example" button fills the three-piece suite scenario | Must | One click produces a valid spec ready to price |
| CFG-07 | Spec can be saved as a draft and reopened | Should | Draft survives a page reload |
| CFG-08 | Spec can be duplicated to start a similar quote | Could | Copy opens as a new draft |

### Pricing engine (PRC)

| ID | Requirement | Priority | Acceptance criteria |
|---|---|---|---|
| PRC-01 | Engine is a pure function: (spec, rule set, rate set) to quote result. No database or UI calls inside | Must | Same inputs always give the same output; unit-testable with no server |
| PRC-02 | Material cost: Pike-sourced fabric by metres needed plus wastage; customer-supplied fabric at zero material cost but with a handling charge; board, bookcloth, binding hardware, labels and print per book | Must | Each material appears as its own line with quantity, unit and rate |
| PRC-03 | Labour and machine cost per production stage (see stages list in the data section), each as worker minutes and machine minutes times hourly rates | Must | Each stage shows minutes and cost separately for worker and machine |
| PRC-04 | Setup cost per job (cutting dies, print plates, machine setup) spread across the run | Must | Setup shown once, plus the per-book share |
| PRC-05 | Complexity factor from rules (e.g. number of distinct swatches, edge finish, mixed fabric weights, multiple volumes) applied to labour time | Must | Factor and the rules that set it are shown |
| PRC-06 | Volume breaks reduce the per-book labour rate above set quantities | Must | Break band used is shown |
| PRC-07 | Rush surcharge when date required is shorter than the calculated lead time; quote still produced with a warning | Must | Surcharge % and the lead-time comparison are shown |
| PRC-08 | Margin added to the base cost from the rate set, with a minimum margin floor | Must | Margin % shown; overrides below the floor need a reason and are flagged |
| PRC-09 | Shipping cost from shipping band, weight and number of parcels or pallets | Must | Weight estimate and band shown |
| PRC-10 | VAT shown separately (20% UK, 0% for export) | Should | Totals ex VAT and inc VAT |
| PRC-11 | All money handled as integer pence or Decimal, never floats; rounding rule documented | Must | Tests prove no rounding drift |

### Constraints and rules (RUL)

| ID | Requirement | Priority | Acceptance criteria |
|---|---|---|---|
| RUL-01 | Max distinct swatches per book (brief's example). If exceeded, split into volumes and add the extra binding and cover cost | Must | Message: "Max 40 distinct swatches per book (rule R-001 v3), so this set needs 2 volumes" |
| RUL-02 | Max pages per book by binding type | Must | Blocks or splits with a reason |
| RUL-03 | Swatch size must fit the book size with margins | Must | Invalid sizes blocked with reason |
| RUL-04 | Minimum order quantity per book type | Must | Warning below MOQ; small-run surcharge applied |
| RUL-05 | Lead-time feasibility: warn when date required is too tight, block when it's in the past | Must | Warning shows required vs available working days |
| RUL-06 | Eco build restricts materials (no PVC, no glue) and adjusts labour (stitching takes longer) | Must | Cost change is visible in the breakdown |
| RUL-07 | Fabric weight above a threshold needs a heavier board | Should | Board upgrade line appears with reason |
| RUL-08 | Every rule result appears in a "Rules applied" panel with rule ID, version and message | Must | Panel lists all fired rules, grouped as blocked, warning, info |

### Quote output (QTE)

| ID | Requirement | Priority | Acceptance criteria |
|---|---|---|---|
| QTE-01 | Quote summary: total, price per book, ex and inc VAT, lead time, validity date | Must | Visible without scrolling on a laptop screen |
| QTE-02 | Line-by-line breakdown grouped as materials, labour, machine, setup, adjustments, margin, shipping, each with its source rule or rate and version | Must | Hover or click on a line shows where the number came from |
| QTE-03 | Cost split chart (materials, labour, machine, setup, margin, shipping) | Should | Chart matches the breakdown totals |
| QTE-04 | Export quote as a branded PDF suitable to send to a customer (customer version hides internal costs and margin) | Should | Two PDF views: internal and customer |
| QTE-05 | Quote status: draft, awaiting approval, approved, rejected, issued, accepted, lost (with lost reason) | Should | Status change is logged |

### Overrides (OVR)

| ID | Requirement | Priority | Acceptance criteria |
|---|---|---|---|
| OVR-01 | Designer can override any line or the final price | Must | Overridden values are clearly marked; original shown struck through |
| OVR-02 | Reason is required: a category (customer relationship, competitor price, complexity underestimated, material price change, other) plus free text | Must | Save is blocked without a reason |
| OVR-03 | Overrides are stored for later analysis (feeds AI-03) | Must | Overrides queryable by rule, category and date |

### History and reproducibility (HIS)

| ID | Requirement | Priority | Acceptance criteria |
|---|---|---|---|
| HIS-01 | Every saved quote stores the spec, the rule set and rate set versions, and the full result | Must | Saved quote returns its spec, both versions, `as_of` date and full result (added) |
| HIS-02 | Reopening an old quote recalculates with its original versions and gets the identical total | Must | Automated test proves this |
| HIS-03 | Quote list with search and filters (customer, date, status, value) | Must | Filters combine with free-text search; results are paged (added) |
| HIS-04 | "Re-price with current rules" shows the old and new totals side by side | Should | Differences explained line by line |

### Admin: rules and rates (ADM)

| ID | Requirement | Priority | Acceptance criteria |
|---|---|---|---|
| ADM-01 | Admin screen lists all rates by category with value, unit and version | Must | Every rate shows value, unit, allowed range and its own version (added) |
| ADM-02 | Admin edits a rate or rule limit; this creates a new draft version, never edits the live one in place | Must | Live version unchanged until approval |
| ADM-03 | Every change is validated before saving (types, ranges, required fields, no contradictory rules, schema check) | Must | Invalid changes are rejected with a reason |
| ADM-04 | Admin can add or edit a rule using a structured form (condition builder), not raw code | Must | A non-programmer can add "if binding = Ring then max pages = 60" |
| ADM-05 | Full version history with diff between any two versions | Should | Any two versions can be compared item by item (added) |
| ADM-06 | Rule sets can be exported and imported as JSON/YAML | Should | Round trip gives an identical rule set |

### Workflow and roles (WF)

| ID | Requirement | Priority | Acceptance criteria |
|---|---|---|---|
| WF-01 | Three roles: Designer, Admin, Approver. Demo login lets the user switch role from a menu (no real passwords) | Must | Role switch visible in header |
| WF-02 | A draft rule or rate change must be approved by a different user before it goes live | Must | The author cannot approve their own change |
| WF-03 | Approval shows the impact report (IMP-01) before the approve button | Must | The impact report is on the same page as, and above, the approve button (added) |
| WF-04 | Every change, approval and override is written to the audit log | Must | Audit screen lists who, what, when |

### Impact check (IMP)

| ID | Requirement | Priority | Acceptance criteria |
|---|---|---|---|
| IMP-01 | For a draft rule or rate change, re-run all saved quotes and list which ones change, by how much, and why | Must | Report shows count changed, total value shift, biggest movers |
| IMP-02 | "Golden quotes" are flagged reference quotes; any change that alters one shows a red warning | Must | Changed golden quotes are listed separately under a warning before approval (added) |

### Integration (INT)

| ID | Requirement | Priority | Acceptance criteria |
|---|---|---|---|
| INT-01 | REST API for price, quotes, rules and rates, documented with OpenAPI (auto-generated) | Must | /docs page live |
| INT-02 | Quote JSON export in a stable schema, standing in for a future ERP or accounts link | Should | Schema documented |

## 7. AI features

None of the AI features produces or changes a price. Each one feeds the rules engine or a human decision, is labelled as AI-assisted in the UI, and works on data labelled as synthetic.

| ID | Requirement | Priority | Acceptance criteria |
|---|---|---|---|
| AI-01 | **Email-to-spec intake.** The designer pastes an enquiry; an LLM (Anthropic Claude, model set by environment variable) extracts a draft spec using structured output against a JSON schema built from the live option lists. Each field has a value, a confidence and the source words | Must | Medium/low confidence fields highlighted amber with the source on hover; missing fields listed as "Ask the customer"; unknown values dropped, never guessed; designer must click **Confirm spec** before pricing; email text treated as untrusted (instructions inside it ignored); 10 extractions per IP per hour; falls back to "AI intake unavailable, please fill the form"; three sample emails (clear, vague, contradictory) |
| AI-02 | **Unusual order flag.** Compare a priced quote with past quotes and explain anything unusual | Must | Robust z-score (median and MAD) on price per book and per swatch against the same book type and swatch band, flag when \|z\| > 3 in plain English; rule checks: rush plus very large run, margin below floor, fabric metres far above similar jobs, customer order far above their history; designer can mark a flag "Checked, OK" with a note (logged); about 200 synthetic past quotes from a fixed seed |
| AI-03 | **Rule suggestions from overrides.** Find patterns in designer overrides and propose rules | Must | Deterministic mining by attribute (cover, binding, eco build, edge, swatch band, customer): at least 5 overrides, at least 70% in the same direction, median adjustment; an LLM may reword the explanation but numbers and the proposed rule come only from the mining step; admin can dismiss or turn a suggestion into a draft rule that goes through impact check and approval; at least 2 suggestions from the seeded data |
| AI-04 | **Similar past quotes.** Show the 3 nearest past quotes with price per book and outcome | Could | Nearest neighbours on normalised spec features |

## 7a. Added on 12 December

These extend the first build. They use the same engine, versioning, approval flow and audit log.

| ID | Requirement | Priority | Acceptance criteria |
|---|---|---|---|
| APR-01 | A quote that is unusual, has a low margin or has a large override needs a second person before it can be issued | Should | Thresholds are rates (margin below 25%, overrides moving the price more than 10%); the author cannot approve; editing an approved quote voids the approval |
| ENQ-01 | An enquiry can start from an email, a phone call or the public contact form, through one extraction step | Should | The same checks apply to all three; the original text can be kept with the quote |
| CHT-01 | A customer can describe an order in a guided chat, with a button or input for every question | Could | Creates a draft quote for staff; never shows a price; works without a model |
| REQ-01 | Staff see new website requests straight away and can mark them as reviewed | Could | Counter in the header; the review is recorded in the audit log |
| CAP-01 | A specialist's notes or recording can be turned into proposed rules | Should | Each proposal quotes its source sentence; unknown rates or options are flagged, not invented; accepted rules go through impact check and approval |
| DSC-01 | An admin can describe a rule in plain English and have it drafted | Could | The engine reads the rule back and tries it on saved quotes; the admin confirms, corrects or discards it |
| ACT-01 | Actual labour, machine time, fabric and waste can be recorded and compared with the quote | Should | A gap is reported only with at least 5 jobs, 70% in the same direction and a median of at least 3%; a change goes through approval |
| FIX-01 | A blocked order is offered valid alternatives | Should | Up to three, ranked by fewest changes and then price, each checked by the engine |

## 8. Non-functional requirements

| ID | Area | Requirement |
|---|---|---|
| NFR-01 | Performance | Pricing a quote returns in under 300 ms; impact check over 500 quotes in under 5 s |
| NFR-02 | Usability | Designer can price the example scenario in under 2 minutes with no training; Pike vocabulary throughout; keyboard friendly |
| NFR-03 | Accessibility | WCAG 2.2 AA: labels on all inputs, colour never the only signal, focus states, axe checks pass in CI |
| NFR-04 | Responsiveness | Works on a laptop (1366 px) and a tablet; mobile is view-only |
| NFR-05 | Reliability | AI and PDF failures never block pricing; clear error messages |
| NFR-06 | Security | API key and secrets in environment variables only; input validation on every endpoint; no secrets in the repo; rate limiting on AI endpoints; demo roles clearly marked as not production auth |
| NFR-07 | Data integrity | Money as integer pence or Decimal; rule and rate versions immutable once live; audit log append-only |
| NFR-08 | Maintainability | Engine, rules, data access and UI in separate modules; type hints and linting (ruff, mypy or eslint and tsc); README explains structure |
| NFR-09 | Testability | At least 90% line coverage on the pricing engine and rules evaluator; every M requirement traced to at least one test |
| NFR-10 | Portability | Runs as a single Windows executable with no install, and as a Docker container |
| NFR-11 | Observability | Structured logs for each pricing call (spec hash, versions, total, duration) |
| NFR-12 | Privacy | Demo data contains no real customer details; pasted email text is not stored unless the user saves it with a quote. Contact-form and chat requests are stored so staff can act on them, and descriptions typed for a rule are kept in the audit log. Uploaded audio is not stored |

## 9. Assumptions to confirm with Pike

All rates, times and past quotes in the prototype are invented estimates and synthetic data.

| # | Assumption built into the prototype | Question for Pike |
|---|---|---|
| A1 | Fabric can be customer-supplied (no material cost, handling charge) or Pike-sourced | How often do customers supply their own fabric, and how is it charged? |
| A2 | Max 40 distinct swatches per book, splitting into volumes above that | What are the real limits per book type and binding? |
| A3 | Labour and machine times are per swatch and per book, by production stage | Which stages exist on the floor, and are times recorded anywhere today? |
| A4 | Margin is a markup on base cost, default 35%, floor 20% | Is margin set per customer, per product or per job? |
| A5 | Lead time = 10 working days base plus production time and dispatch | How is the production queue planned today? |
| A6 | Eco build means PVC-free and glue-free, with stitched or screw-post binding | Which eco options do customers ask for most? |
| A7 | Quotes are valid for 30 days | What is the current validity period? |
| A8 | Specialists override prices often enough to learn from | How often do quoted prices change in practice, and why? |
| A9 | All data in the prototype is estimated or synthetic | Which data could be shared in the KTP for calibration? |
