# ADR 0154: A one-time repair is a record of its own, and no rule ranks it

Status: accepted, Dec 31, 2026 (#50). Point 2 is replaced by [ADR 0160](0160-a-person-orders-the-work.md). Adds to [ADR 0140](0140-a-sample-app-of-its-own.md) and [ADR 0152](0152-a-model-weighs-what-code-looked-up.md).

## Context

Redoubt Home knew only work that comes back. Its dates and its risk say how much it matters. A list from a home inspection is mostly work that is done once: rot in a frame, a missing alarm, a crack. As a note on another job, a repair could not be chosen, could not be marked as fixed, and its estimate was in no sum. Many things in such a list have no work that comes back at all.

## Decision

1. **A repair is a row in `repair`**: the thing, what is wrong, more about it, the day it was noticed, an estimate, and whether it is fixed. The day and both amounts can be unknown, and the page then says so. A thing can have repairs and no jobs.
2. **There is no field for how much it matters.** Nobody wrote that down, and a guess in the log would look like a fact. The model judges it from the words, as it does with a note.
3. **An agent names a repair by an id, such as `R3`**, beside jobs such as `J3`. Code looks it up and writes all the facts. A reminder is for one job or one repair, and the database checks that.
4. **With no model, code ranks no repair.** The fixed order still ranks jobs. It then says how many repairs are open, and that only a model or a person can say how much one matters.
5. **Estimates of open repairs are a sum of their own.** They are not in what a year will cost, because no day is planned. That answer says how many are left out and what they are estimated at. Once a repair is fixed, what it cost counts on the day it was fixed.
6. **Both agents get every open repair before they start**, for the reason in ADR 0152. The agent that says what comes first now also gets every note at the start, as the other one did. In the first runs with Gemma 4 E4B it asked for the notes one thing at a time, also on things that have none. That took 1.5 to 3 minutes for each house, and one run ended with no answer.

7. **Code refuses "nothing needs fixing" while a job is late or a repair is open.** Gemma said it with three late jobs in the log. The model gets the ids and can choose one.

8. **A result about another thing is no reason, and it is left out.** It used to be an error. Gemma chose the right job and also named a note about another one, twice, and the run ended with no answer. An id that doesn't exist is still an error.

## Rejected

- **A job with an interval of many years.** It would need a made-up interval and a made-up risk, and it would be late or not for no reason.
- **Ask a person for a risk.** People with a long list would skip it or pick the same one each time. It can be added later.
- **Rank repairs by estimate or age.** A missing smoke alarm costs $40.

## Consequences

- What the agents get grows with the list of repairs. A tool result can hold 20,000 characters, and a very long list would reach that. Then the agent can't finish, and the page falls back to the rules.
- Repairs are typed by people, so one can hold an instruction. It reaches the model as data, and nothing is saved without a person.
- [What was measured](../evals.md) has scores on made-up repairs.
