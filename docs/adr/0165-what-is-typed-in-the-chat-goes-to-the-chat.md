# ADR 0165: What is typed in the chat goes to the chat, and not to Ask first

Status: accepted, Dec 31, 2026 (#109). Rests on [the scores of the open chat](../spikes/open-chat.md).

## Context

Ask answers from rules and from facts that code looked up. The chat lets a small model write its own queries. If the chat got fewer questions right, each one could go to Ask first, and to the model only when Ask has no answer.

Both were given the same 50 questions about the made-up house, with Gemma 4 E4B as a Mac runs it, and every answer was read by hand.

| Questions | Chat | Ask |
|---|---|---|
| All 50 | 35 | 19 |
| Without the 14 follow-ups and changes, which Ask isn't made for | 26 of 36 | 18 of 36 |
| The 10 of the kind that Ask is made for | 8 | 9 |

## Decision

1. **The chat answers what is typed in it.** Ask stays a page of its own, for a figure that code adds up.
2. **Nothing sorts questions between the two.** A person sees which one they use, and whose words the answer is in.
3. **What Ask knows better is given to the chat as tools,** and not as a way around it. That is #122: the app's own checks, such as what is late, beside the queries.

## Rejected

- **Ask first.** It would win 1 question of the 10 that it is made for, and lose follow-ups, because Ask doesn't know what was said before. Ask also gives a true answer to another question sometimes, and nothing would tell the chat to step in.

## Consequences

- The chat is wrong in a sure voice now and then. The page shows each query and its rows, and says whose words the answer is.
- The chat got 34 right the second time, with a change in 5 questions. So a difference of 2 or 3 says little, and 35 to 19 says enough. Ask was run once.
- 25 of the 36 questions that the chat was improved with were right, and 10 of the 14 that it had not been given.
