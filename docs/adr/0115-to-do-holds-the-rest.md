# ADR 0115: To do holds everything that waits for a person, and Overview holds none of it

Status: accepted, Dec 31, 2026 (#407). It changes where these records put things: ADR 0047 and [ADR 0057](0057-one-signature.md) (the signature was on Overview, and held confirmed guesses too), ADR 0058 (so was the way to take one back), and ADR 0090 (so was the list of what to do).

## Context

Filing could be done in three places: on Overview with a signature, in the review queue with a button for each store, and in the review queue with one button for all above a score. Charges to check stood in a list on Overview, mixed with what nobody has to do. The number at the top counted some of it and not the rest.

## Decision

- **To do has all of it, in this order:** the number, the next question, the charges to check, what matches an earlier choice, the changes that wait for approval, asking the model for more guesses, and the reminders.
- **One signature takes what matches an earlier choice or a rule, and nothing else.** Every name in it is listed, never folded, and the button says how many. "Ask me instead" takes one out and makes it the next question.
- **A guess is never in it.** The page leaves it out, and the server refuses a whole signature that has one said to be an earlier choice, as before.
- **Reminders are not in the count.** They come from the fixed rules of ADR 0090. The charge that was among them is counted, so it stands by itself, with its answer.
- **What only came in is asked about last, and is not in the count.** It is in no total of spending.
- **When the number gets to 0, it says who settled the last of it and when.** That comes from the approvals, so a reload shows the same. The line comes in once, over 800 ms, only if the page was open when it happened. With reduced motion it fades in, in 200 ms.
- **Overview links to To do and settles nothing.** The one question it still asks is about money that came in, because a figure there depends on the answer.
- **The button that approved all above a score is gone, and so is the list of groups to approve or reject.** The command `redoubt suggestions` still has both.

## Rejected

- **Saying that the month is done.** The number is about what is imported so far, and the month may go on.
- **One place for charges in the count and another for reminders on Overview.** A person would look in both.
- **A closing moment after each question.** The next question is the sign that the last one was saved.

## Consequences

- To put several stores right that were never seen before takes one press each.
- A wrong suggestion by a rule can't be rejected on the page. Another answer to it is a choice, and the rule can be removed under Settings, Rules.
- A signature from before this change can still be taken back, also one with confirmed guesses in it.
- Hidden reminders come back when the page is loaded again, as before.
