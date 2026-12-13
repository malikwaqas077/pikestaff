# AI disclosure

University of Suffolk × Pike Textiles KTP (ref 4856). Waqas Ahmad, December 2026.

The brief asks for every AI tool and the prompts. This file is that list. The app's own email-intake feature calls Anthropic's API when a key is set. That call is part of the product, and the prompt it sends is in `backend/app/services/intake.py`. It is not one of the tools that wrote the submission.

## What I decided

I wrote the brief up as a build spec in Claude, then told Claude Code to build the whole thing. I did not type the implementation by hand. I chose the scope (the full spec, including the parts that could have been dropped), a private repository, and a live copy on my own machine. The documents in `docs/` were finished after Claude Code hit its usage limit, in a later session with Grok, from the spec and from the code already in the repo.

I can walk through the pricing order, the versioning and the approval rule at the interview. Where a number in the seed data is an estimate, the design note says so, and the admin screens can change it.

## Tools

| Date | Tool | Used for | What I decided or changed |
|---|---|---|---|
| 11 Dec 2026 | Claude (claude.ai) | The planning document, "Pike Textiles Quote Builder: requirements and build spec" | I asked for the spec and treated it as the build list |
| 11 Dec 2026 | Claude Code, Claude Opus 5.5 | The application, tests, CI, packaging, the live service, the diagrams, the wireframes and `docs/requirements.md` | I said to go ahead and build it. Two messages, quoted in `docs/prompts/` |
| 11 Dec 2026 | Grok (Grok 4.7, in Cursor) | The design note, this disclosure, the traceability script, the README and the PDFs, after Claude Code stopped at its usage limit | Same task, continued. No change to the pricing rules |

Claude Code's session id was `513b0c07-d643-45b6-87ed-f0381322ffa8`. It stopped at 15:31 UTC on 11 Dec 2026 while filling six acceptance criteria that the spec had left blank. Those six are marked "(added)" in `docs/requirements.md`.

## What the model is allowed to do inside the app

The intake model extracts a draft spec from an enquiry. Each field comes back with a confidence and the words it came from. Unknown option values are dropped. Text inside the email is not treated as an instruction. The designer confirms the draft before anything is priced. If there is no API key, or the call fails, the form still works and the screen says the intake is unavailable.

Unusual-order flags and "similar quotes" do not call a model. They are statistics on the stored quotes. Rule suggestions are mined from overrides. A model may reword the sentence. The count, the percentage and the proposed adjustment come from the mining step.

## Prompts

The two messages I sent Claude Code, and a short log of that session, are in [docs/prompts/](prompts/).

## Guided walkthrough

OpenAI Codex assisted with the interactive sampling case, route, navigation and tests. The example uses the project’s existing synthetic order, R-007 and the existing engine. The sampling note is illustrative. The prompts for this walkthrough were transcribed from voice.

- “Okay, what do you think? What what do we know about Pike Textiles”
- “What do you think? How can we do that”
- “I want you to do our demo, about it. Like, you know, I want you to tailor our demo about it, around it”

## Interview extensions · 13 December 2026

OpenAI Codex implemented the additional demonstrations, generated synthetic fixtures and tests, and drafted the walkthrough on a separate branch. The [request, supplied brief and prompt inventory](prompts/2026-12-13-codex-next-demos.md) cover this work. Scikit-learn trained the offline models. The optional text integrations were exercised using replay and mocked responses. No live provider was used to establish benchmark scores.
