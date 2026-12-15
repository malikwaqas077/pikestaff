# 12 December 2026 (evening), Claude Code

Working directory: `pike-ktp/pike-quote`.

## Prompts I sent

Spelling is lightly tidied in prompts 1 to 4. The pasted chat transcript in prompt 4 and the API key in prompt 3 are left out.

1. "Okay, can you please give me a summary of whatever we have done so far in this project so I can feed it to the Claude app of my phone, and we can have all the context of what we have built so far, and we can just have a chat with it. What do you think, should we just take it from here?"
2. "Ok tell me the end user chat bot where is it?"
3. "Ok the chatbot is not very interactive and why don't we have real Claude API key used [API key redacted] i have created this one for you pike-ktp"

4. "Okay, I have just done a chat, and I can see that it's not giving me option for some of the question it asks. For some other question, it does give me the options. So we just want to have it very attractive for the end user. So instead of just asking him to type, just give him an option where he can just select. I'm just going to paste that chat below. I want you to work out with it and add some more questions into it." (followed by a pasted transcript of a test conversation)

5. "Thank you. Our team will be in touch. Start a new request — when we submi the request does it actually appear on the main qoute app or not ?"
6. "Yes, I think so adding a new request counter will let anyone see immediately when a new quotation comes in so they can evaluate and get it done straight away."

7. "when we add the rule should we not also give option to describe it in plain english and Ai will try to make the tentative rule itself and you will than confirm that this is correct or not ?"
8. "can you please use pike real logo and everything"
9. "can we name qoute builder, proper", then "i mean to say this suggest me some proper name which are easy to remmeber and we will not keeping saying this generic name pike quote builder", then "go for pikestaff"
10. "can you please push everything to git and create a readme"

## What changed as a result

- The API key was put in the service's environment file, outside the repository.
- Live testing showed that the intake schema was rejected by the API: too many nullable fields, then too large a grammar. Stubbed tests had not caught this. The model now returns a flat list of found fields, which is normalised and checked by the same validator.
- The customer chat was rebuilt as a real chat. The rules still decide every step. A fast model writes the reply text, which is checked before it is shown.
- Every chat question now has buttons, and the date question has quick picks and a date picker. New questions: per-fabric kind and colourways, fabric weight, fabric supply, edge finish, eco build, cover, cover branding, postcode, name, company, email and notes. There is a progress bar, and the rules are checked as soon as the specification is complete.
- Website requests now show in a "New requests" counter in the staff header, with a review banner on the quote, a History filter and badge, and an audit entry when they are reviewed. Private customers are listed under their own name.
- Rules page: describe a rule in plain English, the AI drafts it, the engine reads it back and tries it on saved quotes, and the admin confirms, corrects or discards it. The staff header was tightened so every menu item fits.
- Pike Textiles branding: logo, colours, Ubuntu font, favicon, and the quote PDF, with a credit line on customer pages.
- The product was named Pikestaff, from "plain as a pikestaff", after Claude suggested several names.
