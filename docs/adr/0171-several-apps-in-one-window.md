# ADR 0171: One server holds every app that has screens

Status: accepted, Dec 31, 2026 (#112). Changes point 9 of [ADR 0146](0146-add-and-remove-an-app.md). Adds to [ADR 0015](0015-local-web-server.md), [ADR 0147](0147-a-name-and-a-theme-for-each-app.md) and [ADR 0170](0170-names-of-its-own.md).

## Context

`redoubt web` refused to start with two apps that have screens, and `redoubt app add` refused the second. A person with two apps had to run two copies of Redoubt, with two databases, two links and two lists of people.

## Decision

1. **The address names the app.** `/apps/NAME/` is the page in that app's colors, and `/api/apps/NAME/...` is the API for it. An address with no name is about the first app by name, so with one app nothing changes.
2. **The endpoints are written once and don't know of this.** `src/redoubt/api/apps.py` takes the name off the address after the guard, and `Here` gives each endpoint the server of that app. It does so only under `/api/`, and what is left is under `/api/` too. So no address goes around a check that the guard makes for the API.
3. **`GET /api/apps` lists them**: the name, what each is called, and its theme.
4. **What there is one of is shared**: the household and its people, the changes that wait, a member's notes, the model, the log and the keys. The agent looks into one thing or answers one turn of a chat at a time, whichever app asked.
5. **Everything else is the app's own**: its screens, queue, forms, files, reader, purpose, test scores, first list and chat. A chat across apps is a later step. ([ADR 0173](0173-one-chat-for-all-apps.md) is that step.)
6. **A question belongs to the app that was asked.** The list of questions leaves out those of the other apps that are here. Its steps open under every name, for the member who asked. Only its own app answers it again or takes a correction, because another reader would read the same words in its own way. Questions to an app that is gone stay in every list.
7. **Two apps can't have a type of note with the same name.** An agent reads notes by the name of their type, so it would read the other app's. Both apps are named in the refusal. Apps with other types share the one way to write a note, which knows the types of all.
8. **Only an app that shows what changed notes a visit.** Otherwise opening one app would hide the news of another.

## Rejected

- **A server and a port for each app.** Two links, and two of everything that belongs to the household.
- **The app in a header or a cookie.** A link could not open an app, and two tabs would change each other.
- **Every route registered once more under a name.** Each new endpoint would have to remember to do it.
- **One screen list with the names of the apps in it.** An app's queue, forms and questions would still need to know whose they are.

## Consequences

- The page has no way to go from one app to the other yet, except its address. ([ADR 0166](0166-a-bar-with-the-apps.md) adds one.)
- There is one bookmark for each member of when they last looked (ADR 0035). Two apps that both show what changed still share it (#116).
- The folder of files is one for all apps, and a file that was added to one is hidden in another (#120).
- An app's code runs in the same process as the others and can reach all of it, as ADR 0146 says. This keeps apps apart for the person, and not from each other.
