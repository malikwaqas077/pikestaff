# 12 December 2026 (evening), Claude Code

Working directory: `pike-ktp/pike-quote`.

## Prompts I sent

1. "Okay, can you please give me a summary of whatever we have done so far in this project so I can feed it to the Claude app of my phone, and we can have all the context of what we have built so far, and we can just have a chat with it. What do you think, should we just take it from here?"
2. "Ok tell me the end user chat bot where is it?"
3. "Ok the chatbot is not very interactive and why don't we have real Claude API key used [API key redacted] i have created this one for you pike-ktp"

## What changed as a result

- The API key was put in the service's environment file, outside the repository.
- Live testing showed that the intake schema was rejected by the API: too many nullable fields, then too large a grammar. Stubbed tests had not caught this. The model now returns a flat list of found fields, which is normalised and checked by the same validator.
- The customer chat was rebuilt as a real chat. The rules still decide every step. A fast model writes the reply text, which is checked before it is shown.
