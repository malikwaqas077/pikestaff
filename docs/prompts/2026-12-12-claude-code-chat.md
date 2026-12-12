# 12 December 2026 (evening), Claude Code

Working directory: `pike-ktp/pike-quote`.

## Prompts I sent

1. "Okay, can you please give me a summary of whatever we have done so far in this project so I can feed it to the Claude app of my phone, and we can have all the context of what we have built so far, and we can just have a chat with it. What do you think, should we just take it from here?"
2. "Ok tell me the end user chat bot where is it?"
3. "Ok the chatbot is not very interactive and why don't we have real Claude API key used [API key redacted] i have created this one for you pike-ktp"

4. "Okay, I have just done a chat, and I can see that it's not giving me option for some of the question it asks. For some other question, it does give me the options. So we just want to have it very attractive for the end user. So instead of just asking him to type, just give him an option where he can just select. I'm just going to paste that chat below. I want you to work out with it and add some more questions into it." (followed by a pasted transcript of a test conversation)

5. "Thank you. Our team will be in touch. Start a new request — when we submi the request does it actually appear on the main qoute app or not ?"
6. "Yes, I think so adding a new request counter will let anyone see immediately when a new quotation comes in so they can evaluate and get it done straight away."

## What changed as a result

- The API key was put in the service's environment file, outside the repository.
- Live testing showed that the intake schema was rejected by the API: too many nullable fields, then too large a grammar. Stubbed tests had not caught this. The model now returns a flat list of found fields, which is normalised and checked by the same validator.
- The customer chat was rebuilt as a real chat. The rules still decide every step. A fast model writes the reply text, which is checked before it is shown.
- Every chat question now has buttons, and the date question has quick picks and a date picker. New questions: per-fabric kind and colourways, fabric weight, fabric supply, edge finish, eco build, cover, cover branding, postcode, name, company, email and notes. There is a progress bar, and the rules are checked as soon as the specification is complete.
- Website requests now show in a "New requests" counter in the staff header, with a review banner on the quote, a History filter and badge, and an audit entry when they are reviewed. Private customers are listed under their own name.
