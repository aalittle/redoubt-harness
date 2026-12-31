# ADR 0164: The chat can be asked about a row or a page

Status: accepted, Dec 31, 2026 (#108). Adds to [ADR 0163](0163-the-chat-stands-beside-every-page.md).

## Context

The chat stands beside a list. "Is this one urgent?" is what a person types there, and the model can't see which one is meant.

## Decision

1. **"Ask about this" in an opened row, and "Ask about this page" above the field.** Either puts what it is about above the field, and it can be taken off. Nothing is sent before the person presses Send.
2. **The browser sends names, and the server reads the page again.** So the model gets only what this member may see now, and the browser can't put words in it. The reading has a trace of its own, as when the page opens.
3. **It reaches the model as the result of a tool, before the question,** and the scanner checks it like any other. The instructions say only that the question is about a row or a page, in words of code. With the row after the question, Gemma twice answered about all the records and not about the row.
4. **The app says where a query finds the row** (`GridRow.record`), so that the model can look up the rest. No form gets that text.
5. **It goes with one question.** The ones after it have it from the conversation, and it is kept with the chat.
6. **A page is given as lines,** 60 at most, and the model hears how many were left out.

## Rejected

- **Sending the words that the page shows.** The server could not tell them from something made up.
- **Adding the page to every question.** A small model answers from what it is given, also when the question is about something else.

## Consequences

- A row that doesn't open has no such button. In Redoubt Home those are the ones under Done.
- A question about a row counts as a job in the trace list, because it can't be asked again by its words alone.
