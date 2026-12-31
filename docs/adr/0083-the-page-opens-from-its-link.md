# ADR 0083: The page opens only from the link that Redoubt prints

Status: accepted, Dec 31, 2026 (#286). [ADR 0142](0142-one-command-shows-it-working.md) replaces point 6: `redoubt web --open` opens the page on a Mac, and hands the link over where no other account can read it.

## Context

The guard ([ADR 0015](0015-local-web-server.md)) keeps websites out. It does nothing about another account on the same Mac, such as a family member's. That account can reach 127.0.0.1 too, and can send any header. The security review read a private note and proposed a change as the owner from an account with no rights. [ADR 0004](0004-household-auth-stand-in.md) says that a login would protect nobody, because whoever has the Mac can read the database. That holds for the owner's own account. Another account can't read `.env`, so it can't.

## Decision

1. **`redoubt web` prints a link with a secret in it.** Opening the link gives that browser a cookie, and sends it on to an address without the secret.
2. **The guard refuses everything else**, the page's own files included. A new route is covered without anyone remembering to.
3. **The secret is new at each start**, and is kept only in memory. So is what the cookie holds. A link or cookie from an earlier start opens nothing.
4. **The link works for as long as that server runs**, so a second browser can use it.
5. **A page that was open before a restart says so** (`locked`, beside the kinds of trouble in [ADR 0053](0053-say-what-still-works.md)), and works again once the new link has been opened.
6. **Redoubt doesn't open the browser itself.** It would have to pass the link to another program, and other accounts can see what programs are started with.

## Rejected

- **A cookie that lasts from one start to the next**, so that a bookmark would work. While Redoubt is stopped, another account can listen on its port. A browser that opened the bookmark would hand over a cookie that still worked later.
- **A link that works once.** The secret is already gone from the address, and a second browser would need a restart.
- **A password.** It is one more thing to forget, and there would have to be a way to reset it.
- **A Unix socket**, which has file permissions. Browsers can't open one.

## Consequences

- Each start needs the new link. A bookmark of the plain address opens a page that says where to look.
- **It is not privacy between members.** Whoever uses the owner's account can still switch profile, as before.
- Browsers send a localhost cookie to every port. If the person opens a page that another account serves on this Mac while Redoubt runs, that page gets the cookie, and could use it until Redoubt stops.
- The link stays in the terminal's window and in the browser's history. Both belong to the person's own account.
