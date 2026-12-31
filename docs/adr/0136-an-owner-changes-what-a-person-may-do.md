# ADR 0136: An owner changes what a person may do

Status: accepted, Dec 31, 2026 (#429). It adds to [ADR 0004](0004-household-auth-stand-in.md) and [ADR 0054](0054-an-owner-adds-people-from-the-page.md).

## Context

A person's role was set when they were added, and nothing but SQL could change it. Someone added as a viewer could never help with To do, and someone added as an owner by mistake stayed one.

## Decision

1. **`change_role` is a proposal of the harness**, as `add_member` is. No pack can redefine it and no agent gets it. Only an owner can ask, and an owner approves.
2. **It names what the person who asked saw.** The proposal holds the old role and the new one. If the role was changed in the meantime, it is refused.
3. **The household always has an owner.** The only owner can't be made a viewer. This is looked at when it is asked for, and again when it is applied, under a lock on `membership`. So two owners who each make the other a viewer can't both succeed.
4. **Whoever approves must still be an owner when it is written.** `approve()` reads the role before the apply function has its lock. Both kinds read it again in the statement that writes, so an owner who was made a viewer a moment ago adds nobody.
5. **It counts at once, on the server.** No cookie, session or token says what a person may do: each request, each approval and each call of a tool reads the role from the database. An action that had begun, such as a file being added or a list being made by the model, is finished. What it proposes at its end is refused.
6. **An open page finds out by itself.** `/api/promises` says which role it answered for, and the strip asks it after each press, when the window gets the focus, and each minute. If the role is not the one that the page shows, the page reads everything again and its screens start again.
7. **The page changes someone else's role, and never your own.** You could not take that back yourself. It is saved on the press, with Undo.

## Rejected

- **A way to change your own role on the page.** Another owner can do it.
- **Ending the person's sessions and tokens.** Each use of a token reads the role already, and their own notes and questions go on.
- **Asking the server more often than each minute.** Nothing is allowed that the new role can't do, whatever the page still shows.

## Consequences

- An owner can make another person an owner, who can then make the first one a viewer. The page says so before it is saved.
- What a former owner proposed still waits, and another owner can approve it.
- It is still not a login: anyone at this computer can pick any name.
- Nobody can be removed yet.
