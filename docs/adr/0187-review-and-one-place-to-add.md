# ADR 0187: To do is called Review, and a house has one place to add things

Status: accepted, Jan 2, 2027 (#216, #217). It changes two points of [ADR 0111](0111-five-places.md): the name To do, and where it stands. It changes point 7 of [ADR 0159](0159-code-drafts-a-change-from-an-answer.md) and the last consequence but one of [ADR 0160](0160-a-person-orders-the-work.md): Add to the log is gone. Older records say To do, and mean this page.

## Context

The page with what waits for a person was called To do. In Redoubt Home, "to do" is also what the house needs. The menu had To do and Work list one above the other, and a person had to learn which was which.

Redoubt Home had two places to add things. The Work list saved a repair at once, with Undo. Add to the log kept the same repair in To do until it was approved (#88).

## Decision

1. **The page is called Review,** in every app. It holds what Redoubt asks a person to decide. "Work list" is what the house needs.
2. **Review stands at the foot of the side, above Ask and Settings.** The places above it are the app's. These three are about Redoubt, and are the same in every app.
3. **On a phone it is the last of the row along the bottom,** not behind Menu. Its number has to be in sight, or nobody knows that something waits. An app that names no places can have more than four others. The rest of those are then behind Menu.
4. **Everything a person adds to a house is added in the Work list:** a repair, work that comes back, and a note. Each is saved at once, with Undo, as the rest of that list is. A `Grid` can have more than one such button (`Grid.also`).
5. **Work that is done is marked in its row.** The Done tab takes another day and the cost.
6. **What a model proposes still waits in Review,** and so does what a person types in the chat. A model can't use the forms of the Work list.
7. **The code keeps its names,** such as `to_do` and `TodoScreen`. Apps use them, and no person sees them.

## Rejected

- **Approvals.** It also holds questions, late work and matches, which nobody approves.
- **Behind Menu on a phone, with Ask and Settings.** The number would be out of sight.
- **Notes only through the chat.** That needs a model to read the sentence, and a house can run with none.
- **Keeping Add to the log for notes alone.** A whole place in the menu for one form.

## Consequences

- An old bookmark of Add to the log opens the first page.
- A note is no row in the Work list. After it is saved, the message with Undo is what says so, and it is listed under What was noticed, as before.
- A note, or work that comes back, that a person adds by hand is no longer looked at twice before it is saved. The message with Undo stays until another change is saved, and for 20 seconds at least. After that the page has no way to take either back, as it had none once they were approved (#219).
