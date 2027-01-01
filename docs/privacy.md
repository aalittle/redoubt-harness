# What stays on your computer

An assistant that runs in the cloud has to send your data to somebody's server to answer you. Then you depend on that company's policy for what is kept, who reads it, and whether it trains a model. Redoubt is built so that you don't have to: the model, the database and the page all run on your computer.

## What Redoubt doesn't do

- **It sends no usage data.** There is no telemetry, no analytics, no crash report and no check for updates.
- **It has no account.** There is no sign-up, and no server of ours for your data to go to.
- **It trains nothing on your data.** Your questions, your data and your answers stay in files and a database that you can delete.
- **Its page loads nothing from other sites**, not even a font. The page tells the browser to refuse anything that doesn't come from your own computer.

## It works offline

You need the internet to install it and to download a model. After that you don't. We ran the sample app on a computer with no network connection: asking for what to fix first, reading the reasons and approving the reminder all worked. That test had no model. With one, it has not been repeated yet.

## What could send data out, and what holds it back

- **A cloud model.** Redoubt can use one, Cohere's, and it is off. It runs only if you add a key, turn it on for yourself, and ask for it on that one question. It is refused if the household holds real data, and a household marked as real can't be changed to made-up later. The code that does this is [one file](../src/redoubt/providers/cohere_api.py), and it is the only one that sends your data to another computer.
- **Another model program**, such as LM Studio or Ollama, if you choose to use one. Redoubt talks to it only on your own computer, and refuses the cloud models that Ollama marks. It can't see what that program does with a question.
- **The programs around it.** Docker and your browser have settings of their own for usage data.
- **An app that you add.** An app's code has all of Redoubt's rights, the internet included. Add only one whose author you trust.

## You can check

Every run leaves a trace on your computer: what was asked, which model answered, what it read, what it proposed, and who approved. The page says each day whether a cloud model answered anything. When it can't tell, it says "Can't confirm" and doesn't guess. And all of the code is here to read.

## What it doesn't protect you from

- **Somebody who can use your account on this computer.** Redoubt's files are closed to other accounts, but its database and backups are not encrypted. Turn on your computer's disk encryption, such as FileVault on a Mac.
- **Other people at your page.** Choosing a name on the page is not a login.
- **A wrong answer.** A model can be wrong, and text in your data can mislead it. It still can't save a change without you, but read what it proposes before you approve it.
- **Old traces.** They can hold your questions. Redoubt deletes them after 30 days, and tells you before it starts to.
- **Old chats.** They stay until you delete them.

No outside firm has reviewed the security. To report a problem, see [SECURITY.md](../SECURITY.md). The design, with its trust boundaries, is in [the architecture](architecture.md#processes-and-trust-boundaries).
