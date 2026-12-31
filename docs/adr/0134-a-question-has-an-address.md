# ADR 0134: A question has an address

Status: accepted, Dec 31, 2026 (#427). It changes how a question is asked in ADR 0055 and where the reading of [ADR 0012](0012-show-the-reading.md) and the trace stand. [ADR 0151](0151-the-page-has-no-parts-for-one-subject.md) took out the sentence with words to change, which points 1, 3 and 5 name. [ADR 0157](0157-an-app-says-what-it-answers.md) replaces point 6.

## Context

Ask had two ways in: a sentence of lists, and under it a conversation with a box of its own. The steps stood open beside every answer. The conversation lived in the page, so a reload or Back lost it, and "older answers may be out of date" stood over what was left of it.

## Decision

1. **One box.** What is typed goes to the sentence's reader first, then to the reader of whole questions, and a "why" goes to the agent. The person doesn't choose between them.
2. **The answer comes first, as a sentence**, with the amount as a way to its rows. Under it is how the question was read: one line for each part, the words it came from, and **Change**. What nobody said is marked as assumed.
3. **Each question has an address**, which holds the id of its run, and the names of the sentence's words where one of them was changed. A reload, Back, and a line under "Asked before" open it the same way.
4. **An amount is worked out again each time.** The trace holds what was asked, how it was read and what opens the answer (`ReadingEvent.opens`), and never an amount. So "Asked before" shows none, though the board does, and there is no older answer to warn about.
5. **Opening an answer again is no question.** Its run is a `screen`, so it isn't listed. A question that the sentence's reader passes on is one question too, under the run that answered it.
6. **A question that nothing may answer stops there** (`Heard.final`): advice, the future, who paid, "not", and a word that isn't known. The next reader would have added up something else. The page says why, shows the nearest thing it can add up, and gives a few questions that work.
7. **The steps wait behind a press.** They open by themselves when something else on the page leads to them.

## Rejected

- **Keeping the answers.** It would copy amounts into a second place, and show an old one as if it were true now.
- **The question's words in the address.** The browser keeps addresses in its history, and other programs read that.
- **Leaving the lists always open.** They read as a form to fill in, and the answer moved below them.

## Consequences

- A question is found as long as its trace is kept, which is 30 days. After that the sentence's address still answers, because the words are in it, and any other says that it is no longer kept.
- Another member's question is never listed, and its address says the same as one that never was.
- An answer that a model wrote at the terminal can't be worked out again. Its steps are shown instead.
- The page has one question at a time. Two answers side by side need two tabs.
