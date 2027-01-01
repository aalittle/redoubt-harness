# ADR 0174: The chat also has a page of its own

Status: accepted, Jan 1, 2027 (#141). Adds to [ADR 0163](0163-the-chat-stands-beside-every-page.md) and [ADR 0173](0173-one-chat-for-all-apps.md). Changes point 1 of [ADR 0166](0166-a-bar-with-the-apps.md).

## Context

The chat stood only beside the pages of an app, 400 px wide. That is little for a long answer with its rows, and a question about two apps had to be asked from inside one of them. A person who comes to ask something, and not to look at a list, had to open an app first.

## Decision

1. **Chat is the first entry in the bar along the top,** at `/chat/`. It is the same chat as the one beside the pages: one list, one open chat, one draft. So a person goes from one to the other in the middle of a conversation.
2. **The bar is there also with one app,** if that app can be asked about. Without it the page would need another way in.
3. **No app stands around it.** At the side are the member's chats and not an app's places. It has colors of its own, the theme `harbor`.
4. **The address has the chat that is open,** `/chat/#/<id>`, so Back, a reload and a bookmark lead to it. The id says nothing, and only its member can open it. The browser's tab says "Chat", because the browser's history would keep a question.
5. **A box for each app says what it can use.** At first that is the app the person came from. In a chat that is there already, it is the apps it has used. A new chat goes on with the boxes as they are. With none ticked, nothing can be sent. With one app there are no boxes.
6. **The question is put to one of the ticked apps, and the page chooses it:** the first that can propose changes, or else the first. The other ones are only read ([ADR 0167](0167-a-query-tool-for-each-app.md)). With several ticked, the page says in which one it can suggest changes.
7. **An app can say where an answer leads** (`ChatPart.leads`): for a view or a check, the page that has those records, and what people often ask next. Under the last answer, code makes buttons of them from what was looked up. The model chooses none of them, and the page that they open is one of the app's own. They stand in the panel too.

## Rejected

- **The chat as the first page, in place of an app.** Most visits are for what is late or new, and an app's first page answers that without a model.
- **A second kind of conversation for the page.** A person would have two lists to look in.
- **Every app ticked at first.** One app more cost 2 of 50 questions (ADR 0167), and most questions are about one app.
- **Next questions that the model writes.** It is one more wait for each answer, and it offers questions that the records can't answer.

## Consequences

- An installation with one app has the bar now, 48 px of it.
- With two apps that can propose changes, a change in the second needs the first one's box unticked.
- A page of an app that is named in `leads` and goes away leads to the app's first page.
