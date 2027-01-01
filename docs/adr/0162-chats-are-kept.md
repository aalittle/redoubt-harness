# ADR 0162: A chat is kept until its member deletes it

Status: accepted, Dec 31, 2026 (#107). Point 6 is changed by [ADR 0173](0173-one-chat-for-all-apps.md): a chat can be about several apps. Changes a consequence of [ADR 0161](0161-the-model-leads-the-chat.md), where a conversation was gone when the server stopped.

## Context

People come back to what they asked yesterday. A chat is private text: it has questions that a member may not want to share, and rows from the app's records. A member's notes have the same needs, and [ADR 0021](0021-memory-is-written-by-its-member.md) answered them.

## Decision

1. **Each turn is saved as it ends,** in the database on this computer, with its queries, their rows and the answer. Nobody has to press Save. If saving fails, the answer is shown and says that it was not kept.
2. **A chat belongs to the member who had it.** Row-level security on `app.membership_id` keeps it from the others, as for notes. A turn can only be in a chat of the same member.
3. **It stays until the member deletes it.** They can delete one or all. The rows are deleted, not emptied, because nothing else refers to them.
4. **Nobody rewrites one.** The app's login can add and delete, and not update.
5. **A backup leaves chats out,** as it leaves out notes. The file isn't encrypted, and any owner can make one.
6. **Removing an app deletes the chats about it,** because they quote its records. The question before it says how many, and that the backup doesn't have them.
7. **After a start, the page opens the last chat,** so that a restart is not something a person has to think about.

## Rejected

- **Saving only the text, and running the queries again.** The rows would have changed, and the answer would stand beside rows that it was not based on.
- **Deleting by age.** The owner wants chats to stay. The member decides.
- **A log of deletions,** as notes have. A note is an approved record that agents read. A chat is not, and a log of its deletion would keep a trace of what a person wanted gone.

## Consequences

- The records of an app are in one more place, so deleting a record from the app doesn't delete it from a chat about it.
- The trace of each run stays for as long as traces do, and holds what it holds for any run ([ADR 0161](0161-the-model-leads-the-chat.md)).
- Postgres may keep the old bytes on disk until it cleans up, as with notes.
- Another start with an empty database has no chats: a backup can't bring them back.
