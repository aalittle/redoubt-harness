# Security

Redoubt keeps a household's private data on one computer. If you find a way to read, change or send that data without a person's approval, please report it in private.

## Report a problem

On this repository's page, open **Security**, then **Report a vulnerability**. Only the maintainer sees the report. Please don't open a public issue for it.

Say what you did, what happened, and which version or commit you used. Use made-up data only, never a real household's.

One person maintains this project. There is no bounty and no promised time to answer. Only the newest version of `main` gets fixes.

## What counts

- SQL or Python written by a model that reads or changes more than it may
- A change that is saved without an approval
- One member who sees another member's notes or runs
- Real data that reaches a cloud model
- Another website, or another account on the same computer, that gets an answer from `redoubt web`
- Text in the data or from a model that a model is given as an instruction, or that the page or the terminal shows as anything but plain text

## Known limits

- An app's Python has all the rights of Redoubt. Install only an app whose author you trust.
- The profile switcher says who you are. It is not a login: whoever can use your account on the computer can choose any member.
- Backups are files that are not encrypted, and Redoubt never deletes them. Members' notes are not in them.
- No outside firm has reviewed the security. Scanning tools have been run: [what they found](docs/security-scan.md).

The design, with its trust boundaries, is in [the architecture](docs/architecture.md#processes-and-trust-boundaries).
