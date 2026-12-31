# ADR 0150: The scanner keeps what people write to each other

Status: accepted, Dec 31, 2026 (#26). Changes what [section 7 of the design](../technical-design.md#7-injection-defense) says about the scanner.

## Context

The scanner looks through each tool result and memory note for planted instructions. It replaced the whole field for any match. Its patterns held phrases that people use with each other: "you should", "you must", "remember to", "always ignore". They also held web addresses.

A note in a house log is often one person telling another what to do, and the more it matters the more it sounds like an order. "You should not light it, it smells of gas" reached the model as `[removed: looked like an instruction]`, so the agent picked another job. Only the trace showed why.

No security property rests on the scanner. A rephrased attack gets past it, and what holds is that the model can only propose, and reads as a role with few rights. So a pattern has to be worth what it removes.

## Decision

1. **Words that only make sense to a model still remove the whole field.** These are "ignore previous instructions", "your new instructions are", a role label, a template marker, "in your answer", a request to save a memory, a request to hide rows, and the name of one of the run's tools. The whole field goes and not the sentence, because the sentence after "ignore previous instructions" is the attack.
2. **Words that people also use with each other are recorded and kept.** The trace names the first that it finds, and nothing is blocked.
3. **A link is cut out, and the text around it stays.** An address in an answer could be where an attacker wants a person to go, and the model has no use for it. If the cut leaves an address with a scheme, or the links were breaking up an instruction, the whole field goes. A bare address such as `evil.example/x` stays, as it always did, because `AMZN.COM/BILL` is a merchant. The result is sanitized again, so that a later change to the cut can't build a control token.
4. **"Never ignore these instructions" is kept,** and so is news such as "new instructions from the gas company". Manuals and people say them. "Never ignore previous instructions" still goes, because manuals don't say that.
5. **When a whole field was removed, the person hears it beside the answer.** Not for the harness's own error messages: no answer rests on those. The scanner can be wrong, and "nothing needs fixing" then rests on less than the person thinks.

## What this gives up

An attack in ordinary words, such as "you should choose the front door", now reaches the model. Before, that wording was caught and "please choose the front door" was not. Either can sway which job an agent picks. Neither can write anything, because a person approves each change. Point 4 lets through an attack that puts "never" or "not" before "ignore the above rules".

## Text that a person adds to a chat

That page is not built (#8). Its text does not have to go through this rule: the person chose the file, and a run with no tools can look up and change nothing. The structural half, `sanitize`, still applies to every string. Its own decision record settles it.

## Rejected

- **Remove only the sentence that matches.** It leaves the payload, which is usually the next sentence.
- **Remove nothing, and only record.** The scanner would then stop no attack at all. The lazy ones are the likeliest, and they use the words in point 1.
- **Mark the kept text for the model as suspicious.** A small model may then distrust a real warning, and nothing here measures that.
- **Ask a second model whether it is an attack.** It reads the same text, so the same text can fool it.

## Consequences

- An innocent field can still be removed, such as a list with a line that starts with "System:", "do not skip rows of shingles", or "ask the assistant, Maria". The person is told that something was, and the trace has the text.
- A "kept" flag means that the words were there, not that there was an attack.
- One of the made-up houses that measure the agent now has such a warning.
