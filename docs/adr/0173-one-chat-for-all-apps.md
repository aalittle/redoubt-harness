# ADR 0173: A chat belongs to its member, and each question to an app

Status: accepted, Jan 1, 2027 (#151). Changes point 6 of [ADR 0162](0162-chats-are-kept.md), and point 5 of [ADR 0171](0171-several-apps-in-one-window.md) for the chat.

## Context

Each app had its own chats, and one of them open. With two apps in one window, the conversation changed when the person went to the other app. A question about both had to stay in the app where it began. A person remembers what they asked, and not where.

## Decision

1. **A member has one list of chats and one open chat.** They are the same in every app. The list says which apps each chat is about, if there are several.
2. **Each question is put to one app: the one that is open.** Its skills, checks and changes are the ones that the model has for that question. The other apps can be ticked, as in [ADR 0167](0167-a-query-tool-for-each-app.md). In a chat that goes on in another app, the apps it has used are ticked.
3. **An answer says which app its rows are from,** unless that is the open one. Its steps open in the app that it was put to, and a saved change is undone there.
4. **The model reads an earlier query under the name that its app's tool has now.** `run_query` is always the tool of the app that is asked. In a turn that was put to another app it is renamed to `run_query_<app>`. Otherwise the model would take one app's tables for the other's.
5. **Removing an app deletes each chat in which it was asked or looked in,** all of it. The question before it says how many, and that what they say about other apps goes too. A server that runs meanwhile forgets them as well: it asks the database whether an open chat is still there, and never brings back one that was deleted.
6. **Each turn is kept with the name of its app.** A turn from before this has the app that its chat began in. So there is no migration.

## Rejected

- **Deleting only the turns of the app that is removed.** The next answers repeat what those said, so its records would stay in text that looks as if it were about another app.
- **Keeping a chat in the app where it began, and showing it in the others to read.** A person would see their chat and not be able to type in it.
- **All apps' changes in one question.** The model would choose among every app's tools. A small model already loses answers with one tool more (ADR 0167).

## Consequences

- What was found in one app is told to the model when the next question goes to another, for six turns. It is the same model on the same computer, and the same member. No query sees two apps.
- A chat in which two apps were asked is lost when one of them is removed.
- Two tabs on two apps share the open chat. A question from a tab that shows another chat is refused, as before.
