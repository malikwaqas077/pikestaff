# AI disclosure

University of Suffolk × Pike Textiles KTP (ref 4856). Waqas Ahmad, December 2026.

The brief asks for every AI tool and the prompts. This file is that list. The app's own AI features call Anthropic's API when a key is set. Those calls are part of the product, and their prompts are in `intake.py`, `capture.py`, `describe.py` and `chat.py` under `backend/app/services/`. It is not one of the tools that wrote the submission.

## What I decided

I wrote the brief up as a build spec in Claude, then told Claude Code to build the whole thing. I did not type the implementation by hand. I chose the scope (the full spec, including the parts that could have been dropped), a private repository, and a live copy on my own machine. Most of the code and the documents were written by AI tools under my direction. I used the app as it was built, and asked for changes to the layout, the customer chat, the new-requests counter, plain-English rules, the branding and the name.

I can walk through the pricing order, the versioning and the approval rule at the interview. Where a number in the seed data is an estimate, the design note says so, and the admin screens can change it.

## Tools

| Date | Tool | Used for | What I decided or changed |
|---|---|---|---|
| 11 Dec 2026 | Claude (claude.ai) | The planning document, "Pike Textiles Quote Builder: requirements and build spec" | I asked for the spec and treated it as the build list |
| 11 Dec 2026 | Claude Code, Claude Opus 5.5 | The application, tests, CI, packaging, the live service, the diagrams, the wireframes and `docs/requirements.md` | I said to go ahead and build it. Two messages, quoted in `docs/prompts/` |
| 11 Dec 2026 | Grok (Grok 4.7, in Cursor) | The design note, this disclosure, the traceability script, the README and the PDFs, after Claude Code stopped at its usage limit | Same task, continued. No change to the pricing rules |
| 11 Dec 2026 | Claude Code, Claude Opus 5.5 (second session) | Simplifying the quote screen | I asked for a cleaner screen with every field kept |
| 11 to 12 Dec 2026 | OpenAI Codex | Six extra workflows: quote approval, knowledge capture, call and form intake, actual costs, alternatives and customer chat; the guided demo | I supplied the handover brief and tested the result |
| 12 Dec 2026 | Claude Code, Claude Opus 5.5 | Review and correction of the Codex work, the rebuilt chat, the request counter, plain-English rules, branding and README | I tried the chat and asked for buttons, more questions, the counter, plain-English rules and the name |
| 13 Dec 2026 | OpenAI Codex | Eight interview demos on the separate `interview/next-demos` branch. They are not part of this version | I supplied the brief. Its prompts are logged on that branch |
| 14 Dec 2026 | Claude Code, Claude Opus 5.5 | Checking and updating these documents, re-running the tests, completing the prompt log | I asked for the documents to be checked |

Claude Code's session id was `513b0c07-d643-45b6-87ed-f0381322ffa8`. It stopped at 15:31 UTC on 11 Dec 2026 while filling six acceptance criteria that the spec had left blank. Those six are marked "(added)" in `docs/requirements.md`.

## What the model is allowed to do inside the app

No model sets a price. The intake model extracts a draft spec from an enquiry. Each field comes back with a confidence and the words it came from. Unknown option values are dropped. Text inside the email is not treated as an instruction. The designer confirms the draft before anything is priced. If there is no API key, or the call fails, the form still works and the screen says the intake is unavailable.

Unusual-order flags and "similar quotes" do not call a model. They are statistics on the stored quotes. Rule suggestions are mined from overrides. A model may reword the sentence. The count, the percentage and the proposed adjustment come from the mining step.

Models also propose rules from a specialist's notes or a plain-English description, and word the replies in the customer chat. Proposed rules are checked against the options and rates that exist, then need an admin to accept them and a second person to approve them. A chat reply that mentions money is replaced by a scripted line.

## Prompts

My messages to each tool are in [docs/prompts/](prompts/):

- [11 Dec, Claude Code](prompts/2026-12-11-claude-code.md): the first build
- [11 Dec, Grok](prompts/2026-12-11-grok.md)
- [11 to 13 Dec, Claude Code](prompts/2026-12-11-claude-code-evening.md): clean-up, the handover brief and the review
- [11 and 12 Dec, Codex](prompts/2026-12-11-12-codex.md): the extra workflows
- [12 Dec, Claude Code](prompts/2026-12-12-claude-code-chat.md): chat, rules, branding and name
- [14 Dec, Claude Code](prompts/2026-12-14-claude-code-docs.md): document check

**TO ADD BEFORE SUBMISSION:** the claude.ai messages that produced the build spec and the two briefs. They are not saved on the computer used for the build.

## Guided walkthrough

OpenAI Codex assisted with the interactive sampling case, route, navigation and tests. The example uses the project’s existing synthetic order, R-007 and the existing engine. The sampling note is illustrative. The prompts for this walkthrough were transcribed from voice.

- “Okay, what do you think? What what do we know about Pike Textiles”
- “What do you think? How can we do that”
- “I want you to do our demo, about it. Like, you know, I want you to tailor our demo about it, around it”

## Interview extensions · 13 December 2026

OpenAI Codex implemented the additional demonstrations, generated synthetic fixtures and tests, and drafted the walkthrough on a separate branch. The [request, supplied brief and prompt inventory](prompts/2026-12-13-codex-next-demos.md) cover this work. Scikit-learn trained the offline models. The optional text integrations were exercised using replay and mocked responses. No live provider was used to establish benchmark scores.
