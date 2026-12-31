# ADR 0161: In the chat the model leads, and code shows what it did

Status: accepted, Dec 31, 2026 (#105). For the chat alone, it changes what [ADR 0089](0089-the-agent-on-the-page.md) rejected, a chat window, and what [ADR 0148](0148-an-agent-for-open-questions.md) rejected, SQL for the agent. Ask and the app's own agents stay as they are.

## Context

Ask tries rules first, then small agents that pick from facts that code looked up. That keeps its figures right. It also means that nobody can ask what wasn't planned for, or ask what comes next. The owner wants to talk with the model in an open way, about the records and about anything else.

A small local model that writes its own queries makes mistakes. So the question is less how to keep it from a mistake, and more what a mistake can do, and whether a person can see it.

## Decision

1. **The model leads.** It decides what to look up, writes the SQL, reads what comes back, and may look again. It gets the last six turns of the conversation.
2. **A query runs as the app's read role**, through `query_isolation.py`, as all SQL of a model does. The tool gives no other way to the database.
3. **It changes nothing.** It can propose the kinds of change that the app lists in `ChatPart.changes`. A person approves each one, as anywhere else. A viewer's chat has no such tool.
4. **The answer is the model's own words, and never stands alone.** Each query, its rows and its errors go to the page with it, and so does each skill it read.
5. **Code tells it to go on once,** if it offers to look instead of looking, or stops after a query that failed or found nothing. It is a run of its own in the trace, and a step that the person sees. There is no second time.
6. **Code corrects a claim to have changed something.** Small models say "I've added it" without a proposal.
7. **An app's skills are data.** The model sees their names, and reads the steps through a tool, scanned like any result.
8. **It asks only the model on this computer.** There is no route to a cloud model, whatever the member chose for Ask.
9. **No tool reaches the internet.** The rows it reads are private, and some of their text was written by others. A tool that sends something out would let such a text carry them away.
10. **A conversation belongs to the member who had it.** No other member can see it or stop it.

## Rejected

- **Checking each figure in the answer against the rows.** A right figure can stand beside the wrong words, as ADR 0148 says. The rows are shown instead.
- **A list of allowed queries.** That is what Ask has.
- **One query across apps.** Each app has a read role of its own, and none can see another's views.

## Consequences

- An answer can be wrong and sound sure. The page has to say whose words it is.
- One question at a time, because there is one model. A second is refused with a message.
- Each app writes what its views hold in words, and that takes up room in what the model reads.
