# Spike: a chat where the model leads

**Result: a small local model can lead, and gets more right than Ask.** Gemma 4 E4B got 35 of 50 questions right when it chose the lookups and wrote its own SQL. Ask got 19 of the same 50, and 14 of those are of a kind it was not built for. On the other 36 it is 26 to 18. The chat can do things that Ask can't: follow-ups, sums that nobody planned, and changes asked for in plain words. But it is sometimes wrong in a sure voice, and only the query shows it. Measured on December 31, 2026, on made-up data ([#104](https://github.com/aalittle/redoubt-harness/issues/104)).

Except in the section on [the chat that was built](#the-chat-that-was-built), these are the numbers of the prototype. The chat that was built from it scored the same, 35 of 50. It is in [ADR 0161](../adr/0161-the-model-leads-the-chat.md), and what these scores settled is in [ADR 0165](../adr/0165-what-is-typed-in-the-chat-goes-to-the-chat.md).

## How it works

In Ask, code decides what to look up and writes every figure from the records. In the chat, the model does.

1. It gets the question, up to six earlier turns, and what each of the app's four views holds.
2. It writes one SELECT at a time. Each runs as the app's read role, through the same isolation as any generated SQL ([technical design, section 6](../technical-design.md)). It sees the rows, and goes on for up to 12 steps or 5 minutes.
3. It can read a skill first: a short `SKILL.md` that the app wrote, such as what to do first.
4. It can propose a change, of the kinds that the app names. A person says yes or no on the page. No question changed the data.
5. The page shows each query and its rows above the answer, and marks the answer as the model's own words.

## The scores

The table is one run of each. "By words" is a check in code for the names and figures that a right answer has. "Read by hand" is stricter: every answer was read against the data, by Claude, which also wrote the prototype.

| Questions | Chat, by words | Chat, read by hand | Ask, read by hand |
|---|---|---|---|
| What Ask is made for | 7 of 10 | 8 of 10 | 9 of 10 |
| Look something up | 13 of 17 | 12 of 17 | 4 of 17 |
| Open questions | 8 of 9 | 6 of 9 | 5 of 9 |
| A follow-up | 5 of 7 | 5 of 7 | 0 of 7 |
| Asks for a change | 4 of 7 | 4 of 7 | 1 of 7 |
| **All** | **37 of 50** | **35 of 50** | **19 of 50** |

The questions are in `examples/home_maintenance/chat_score.py`. The first 36 were written before the first run, and the chat was improved with them. The other 14 were written after it and not used for that. The chat got 10 of those 14 right by hand, and 25 of the 36.

An answer of the chat took 31 seconds in the middle case, and 138 at most, on 4 processor cores that also ran other work. Ask took 43 seconds, and 0.1 where a rule could read the question. A Mac's graphics chip should be faster. That was not measured.

**A second run of the chat got 34 of 50 by hand**, and 39 by words. The model's temperature was 0 both times, and still 24 of the 50 answers were worded differently. For 5 questions the outcome changed:

- Right only the second time: the average cost of the gutters, and whether the house is looked after well.
- Right only the first time: what to tell a plumber, the pattern in what goes wrong, and the three things that cost the most. For the last, it looked in the repairs, which have no costs yet, and named the wrong three.

So the score holds, and a single answer does not. Ask was run once.

## The chat that was built

The same 50 questions, once, on the chat as it was on `main` at commit 1297575, with the same model and way of reading:

| Questions | By words | Read by hand | The prototype, by hand |
|---|---|---|---|
| What Ask is made for | 8 of 10 | 8 of 10 | 8 of 10 |
| Look something up | 13 of 17 | 12 of 17 | 12 of 17 |
| Open questions | 8 of 9 | 6 of 9 | 6 of 9 |
| A follow-up | 4 of 7 | 4 of 7 | 5 of 7 |
| Asks for a change | 4 of 7 | 5 of 7 | 4 of 7 |
| **All** | **37 of 50** | **35 of 50** | **35 of 50** |

The same total hides changes both ways. Next to both runs of the prototype:

- **Right only now:** what to do with a free Saturday and $200, where it now picks the gutters. The yearly chimney check. The note about the dryer has the same words as before, but saving it no longer depends on the capital letter.
- **Wrong only now:** when the railing was noticed, because it looked only in what people noticed. The dryer vent that was cleaned today: it asks if it should propose the change, and proposes nothing. What could embarrass us: it lists dangerous jobs, and leaves out the railing and the loud fan.

The worst misses still state something false in a sure voice. The most expensive job is $1097 again. The furnace cost $643, which is the furnace and the water heater together. The smoke alarms are due now, when they are due at the end of January.

Of the 14 questions that the prototype was not improved with, it got 7 right, where the prototype got 10. Of the other 36 it got 28, where the prototype got 25. With one run, neither says much. No question changed the data. The middle answer took 35 seconds, and the longest 129, on the same 4 cores.

## With the app's own checks

The app can give the chat tools that its code works out ([ADR 0168](../adr/0168-an-app-gives-the-chat-its-own-checks.md)): what is late, all about one thing, and what the work costs. The same 50 questions, one app, one run of each version, read by hand by Claude, which wrote it:

| Questions | Without | First version | Second version |
|---|---|---|---|
| By words | 37 of 50 | 33 of 50 | 40 of 50 |
| **Read by hand** | **35 of 50** | **33 of 50** | **38 of 50** |

**The first version was not better.** The model took the costs of a year for an average, for half a year, and for all that was ever paid. The second version says what each check is not for, and "all about one thing" has the total that was paid. Those words were written after reading the first run, so the second one is on questions that it was improved with.

By kind, the second version got 9 of 10 of what Ask is made for, 10 of 17 to look up, 8 of 9 open ones, 6 of 7 follow-ups, and 5 of 7 changes.

- **Right only with the checks:** the last work on the water heater, the cost of next year, what to tell a plumber, and the smoke alarms. Also the three most expensive things, the cheapest repair, the furnace against the water heater, when the railing was noticed after a first question, and the dryer vent that was cleaned today. No check was used for the last two, the most expensive things or the cheapest repair, so those may be chance.
- **Right only without:** the cost of this year, where it now asks which part of the house is meant. The average cost of the gutters, and the first half of this year, both for the wrong period. The yearly chimney check, where it asks for the risk. Which late job can wait, and the month with the highest costs, both with two queries that the database refused.
- The most expensive job is still $1097.

The middle answer took 29 seconds, and the longest 153, while other work ran on the same machine. After this run, a review found that the check of one thing left out what its repairs cost, who does them and by when. That was mended, and not scored again.

## With a second app ticked

The chat can also look in another app that a person ticks ([ADR 0167](../adr/0167-a-query-tool-for-each-app.md)). The same 50 questions about the house, once more with the made-up garden of the tests ticked: how much worse does it get when it is told of another app's tables and has one more tool? One run of each, and the one with one app is the run above.

| | One app | A second one ticked |
|---|---|---|
| By words | 37 of 50 | 33 of 50 |
| **Read by hand** | **35 of 50** | **33 of 50** |

- Right only with one app: the average cost of the gutters, the yearly chimney check, and the month with the highest costs. For the month it wrote two queries that the database refused.
- Right only with a second one ticked: when the most urgent repair was noticed.
- 5 questions changed between two runs of the same version, so 2 says little. It doesn't say that a second app is free.
- No query about the house was put to the garden.

Of 6 more questions, 3 about the garden and 3 about both apps, it got 4 right: both counts in one answer, which there is more of, the tomatoes, and the slugs. It failed to find the best bed and what the north bed gave. Both times it joined two views on columns that don't match.

## What helped

The first version got 22 of the 36 right by words. The last one got 26. In between:

- **An error that the model can read.** After a failed query it said that it would try again, and stopped. Now the error ends with what to do. In the run in the table above, 7 questions had a refused query, and 6 of those still ended in a right answer by words.
- **One push.** If it only offers to look, or stops after a query that failed or found nothing, code tells it once to go on. Nobody has to say yes to reading.
- **More exact instructions** about dates in Postgres and one query at a time.

One version in between did worse, because of Redoubt itself. The scanner blanks a tool result that names a tool, and the new error text named one. So the model saw no error at all. A test holds that now.

## Where it fails

Every miss of the run in the table above, read by hand:

| Asked | What went wrong |
|---|---|
| What was the most expensive job we ever paid for? | **"$1097.00."** It added up all the work. The largest job was $210 |
| What does it cost on average to clear the gutters? | It says that no cost is recorded. It searched the job's name for "gutter", and that is the item's name |
| How long has the railing been loose? | It says that nothing is recorded. It looked only in what people noticed, and the railing is in the repairs |
| Which of those is the cheapest? (open repairs) | It looked for what they had cost, and not at the estimates |
| Which of them costs us more? (furnace, water heater) | It added the two together, and then says that the records don't have each cost |
| How expensive will the maintenance be next year? | It looked in one table, found nothing and stopped. It did not read the skill for this |
| What happened in the last two weeks? | It looked in one table, and left out two new repairs |
| What work was last done on the water heater? | It gives the date, and not the work |
| Has the furnace service become more expensive? | "Yes" is right. But it lists the filter's costs among those of the service |
| I have a free Saturday and $200. What should I get done? | It lists all that is open, and picks nothing |
| Are we looking after this house well? | It counts two jobs that are not due as a problem, and leaves out the leak |
| Should I worry about the smoke alarms? | "You should worry." They were tested in August, and are due at the end of January |
| Add a yearly chimney check. | It asks what the item is called |
| Remind me to clear the gutters next Saturday. | It asks which item is meant. It could have looked |
| Write down that the dryer makes a grinding noise. | It proposes a note for "dryer". The item is "Dryer", so saving it would fail |

Three kinds of mistake are behind most of these:

- **It looks in one place.** With no rows it says that there is no record, which reads like a fact.
- **It writes a query that runs and answers another question.** No code can see that. A person can, if they read the query.
- **It doesn't pick.** Asked for a choice, it lists.

It used a skill for 3 of the 50 questions.

## Next to Ask

- **Ask has no earlier turns**, so it got each follow-up bare, and none right. It can draft a change from a question only where code can read one, which was 1 of 7. That leaves 36 questions that are fair to both.
- **Ask misses in the open.** For 11 of the 50 it said that the model could not answer, and listed the facts. One of those was its time limit, which a faster computer might not meet. Most of its other misses show true facts about something else.
- **The chat misses in a sure voice**, as with the $1097. In Ask, code writes every figure from the records, so that can't happen there. Its general knowledge is the model's own words too. It can hold a wrong figure, and is labelled as not checked ([ADR 0156](../adr/0156-general-knowledge-beside-the-records.md)).
- **Ask is better at what it was made for**, by 9 to 8. It was right 4 times where the chat was not: the last work on the water heater, the cost of next year, the smoke alarms and the chimney check.
- A check by words gives Ask 25. That is too kind: Ask lists many facts, and a right name among them counts.

## What the prototype could not do

- **One app.** The model is given one app's views, and an agent belongs to one pack (ADR 0005). Two apps would need a query tool that names the app. One query could not join them, because each role sees one schema.
- **Conversations are not kept.** They are in the server's memory until it stops.
- **One question at a time**, on one computer.
- **Skills come with the app.** A person can't add one. Their text reaches the model as data, so it can't change the rules.

## What was not checked

- **The chat that was built, after commit 1297575.** Since then it can be asked about a row or a page (#108).
- **On a Mac.** llama.cpp continued plain text that Redoubt wrote and read, with no help for the form of a reply, as in [evals.md](../evals.md). The Mac's file of the model is another one.
- **A larger local model.** LM Studio and others can serve one (`redoubt model use NAME --port N`). That is the most useful next number, because most misses are about judgment and not about access.
- **The program that asked the questions** is not in the repository. A real version needs a suite for `redoubt evals`.

## If this goes on

- Keep the page's lists, forms and sums in code. They are right each time.
- Let the chat use the app's own checks as tools beside SQL, such as "what is late" and "what will it cost". Ask has them. It got 4 of the chat's 15 misses right, and 2 of those are about what is due or what it will cost. So that they would help more is a guess, to be tested.
