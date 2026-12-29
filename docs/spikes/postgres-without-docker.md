# Spike: Postgres without Docker

**Result: it works, with a build that is not one of the Python packages.** The Linux build of Postgres 16.16 from zonky passed every database security test. Making the data folder, the first start and `redoubt db setup` took 1.8 seconds together. The three Python packages that ship Postgres all lack the security fixes of November 12, 2026, so Redoubt should not use them. Measured on December 28, 2026, on Linux. The Mac build is a separate one, made by EnterpriseDB, and nothing has run on it yet.

Docker stays until there is an ADR that replaces it. This page is what that decision needs (issue 336).

## What was tried

Each one holds the Postgres programs, ready to run, with nothing to install and no administrator password. The Mac sizes are for Apple Silicon.

| | Postgres | Mac download | On the Mac's disk | Oldest macOS | Signed by | Has the November 2026 fixes |
|---|---|---|---|---|---|---|
| Docker `postgres:16`, today | 16.16 | not measured (Linux: 172 MB) | not measured (Linux: 668 MB) | | | yes, if the image was pulled since |
| [zonky 16.16.0](https://github.com/zonkyio/embedded-postgres-binaries), from Maven Central | 16.16 | 62 MB | 298 MB | 12 | EnterpriseDB | **yes** |
| [pixeltable-pgserver](https://pypi.org/project/pixeltable-pgserver/) 0.7.2 | 16.15 and 18.6 | 21 MB | 70 MB | 11 | nobody | no |
| [embedded-postgres](https://pypi.org/project/embedded-postgres/) 18.6.3 | 18.6 | 12 MB | 42 MB | 11 | nobody | no |
| [pgembed](https://pypi.org/project/pgembed/) 0.2.0 | 17.9 | 83 MB | 160 MB | 15 | nobody | no |

"Signed by" is what the file says. "Nobody" means an ad hoc signature, which names no developer. The signatures were not checked for being valid, which needs a Mac. The oldest macOS is the highest that any program in the package asks for.

The zonky download can be cut. By what the programs link to, Redoubt needs 23 of its files. With the Apple Silicon half of each and the shared files, that is about 64 MB on disk and 15 MB compressed. This was worked out from the files. The smaller copy was not built or run.

## Speed and memory

On 4 CPUs of a cloud Linux machine, the middle of 3 runs, with safe writes on:

| | Make the data folder | Start | Memory when idle |
|---|---|---|---|
| zonky 16.16 | 0.47 s | 0.11 s | 23 MB |
| pixeltable-pgserver, 16.15 | 0.38 s | 0.11 s | 18 MB |
| pixeltable-pgserver, 18.6 | 0.40 s | 0.11 s | 22 MB |
| embedded-postgres, 18.6 | 0.41 s | 0.11 s | 22 MB |
| pgembed, 17.9 | 0.39 s | 0.11 s | 18 MB |
| Docker `postgres:16` | 1.2 to 2.5 s, with the start | 0.3 s | 20 MB, without Docker itself |

- From nothing to a database with all of Redoubt's tables took 1.8 s with zonky, in one run.
- An empty data folder is 39 MB. With the made-up household in it, it is 43 MB.
- Docker was measured on Linux, where it needs no virtual machine. On a Mac it does, so this table does not show what Docker costs there.

## Do the security tests pass?

Every test ran on four of the five: 1,650 harness tests with finance not installed (71 skip here, on every database), and 1,996 finance tests. Three harness tests fail on this machine with any database, because the tests run as root here. They are not counted below.

| | Harness tests that failed | Finance tests that failed |
|---|---|---|
| zonky 16.16 | **0** | **0** |
| pixeltable-pgserver, 16.15 | 5 | 1, then 0 |
| pixeltable-pgserver, 18.6 | 5 | 0 |
| pgembed, 17.9 | 5 | 1, then 0 |

"1, then 0": run with `--locale=C`, one finance test failed. Its file passed when run again with `C.UTF-8`. The rest of the tests were not run again with it.

embedded-postgres was only started and set up. It is the same Postgres 18.6 as one that was tested.

The 5 failures are the same tests each time, and none shows a hole. One control was not tested on these three packages, though: getting control back from a query that ignores a cancel.

- Four need XML, which these packages leave out. Three check that the read role may not call an XML function, and Postgres stops earlier, with "unsupported XML feature". One uses a slow XML query to check that Redoubt gets control back. That test needs another slow query there.
- One adds the `dblink` extension to check that the audit refuses it. These packages don't have it.

The roles, the passwords, the read-only role and the audit work on all five: `redoubt db setup` made its 86 changes on each without an error. On 17 and 18, every function that Redoubt takes away from its roles is still taken away. Those versions add functions, and the list in `bootstrap.py` was written for 16. Six of the new or changed ones were tried as the read role: none changed anything or showed anything but the server's own counters. The rest were only read by name, so a move to 17 or 18 needs its own look.

## What decides it: security fixes

Redoubt runs SQL that a model wrote, so a hole that needs only an ordinary login counts here. Postgres [16.16](https://www.postgresql.org/docs/16/release-16-16.html) closed more than 40 holes at once on November 12, 2026. The worst, [CVE-2026-6460](https://www.postgresql.org/support/security/CVE-2026-6460/) (8.8 of 10), needs a user who can create objects, which the read role can't. Others are in functions that a plain `select` can call: `ts_rank_cd` could write past its memory (CVE-2026-116317).

How long zonky took to publish each release:

| Postgres | Released | At zonky | Days |
|---|---|---|---|
| 16.16 | November 12, 2026 | November 16 | 4 |
| 16.15 | August 13, 2026 | August 26 | 13 |
| 16.14 | May 14, 2026 | May 29 | 15 |

Six weeks after 16.16, no Python package has its fixes. pgembed misses the two releases before that one too. So zonky is the best of these, and still not fast enough alone. Redoubt needs a second source for the weeks when zonky is late, and must say so when the Postgres it runs is too old.

## What is lost without Docker

1. **The wall around the server.** In Docker, a hole in Postgres reaches the household's database but should stop at the container. Without Docker it also reaches the person's own files.
2. **The memory limit.** `compose.yaml` caps the database at 2 GB, as a backstop against a generated query. Without Docker nothing does.

## What Redoubt would have to do itself

1. **Not use the packages' own start code.** All three make a server that asks for no password (`--auth=trust`). In this spike `initdb` and `pg_ctl` were called directly, with passwords on.
2. **Close the network port.** With zonky, `redoubt db setup` also worked with no port open, through a file in a folder that only one account can enter. Another account was refused. It needs only `REDOUBT_DB_HOST=/that/folder`. The folder's path must be short: macOS allows about 100 characters.
3. **Choose the language setting.** With `--locale=C`, Postgres does not turn `É` into `é`, so French store names are not matched, and one finance test fails. With `C.UTF-8` it passes. The name of that setting differs on a Mac.
4. **Start again after a crash.** After the server was killed, a new start was refused for the first 1.5 to 2 seconds, and then worked. A start must try again a few times.
5. **Stop the server.** It keeps running after Redoubt closes, unless Redoubt stops it.
6. **Move the data over.** `redoubt db backup` from Docker and `redoubt db restore` into zonky 16.16 worked on the made-up household, in under a second for 509 rows. The backup leaves out members' notes, so the move needs its own way to carry them.

## Recommendation

1. Use zonky's build of Postgres 16, cut down to what Redoubt needs, with its version and checksum pinned. It is the version Redoubt is tested on, so none of its SQL changes.
2. Try it on a Mac inside the spike for the Mac app (issue 341). If it works there, write the ADR that replaces Docker for people who install Redoubt. Tests and GitHub can keep Docker.
3. Before that ADR, settle three things. Can the server run in macOS's sandbox, as generated Python already does ([ADR 0024](../adr/0024-a-python-launcher-for-the-sandbox.md))? What replaces the memory limit? Where does a new Postgres come from when zonky is late: EnterpriseDB directly, or Redoubt's own build? If one has no answer, the ADR says that the risk is accepted.
4. Don't add any of the three Python packages.

## Not known yet

- Nothing was run on macOS: whether Gatekeeper lets it start, whether Apple notarizes an app that holds it, the tests, its speed and its memory.
- zonky says its build is made for tests. Its Mac files are signed by EnterpriseDB, so they come from there. The licences of all the parts must be read before Redoubt ships them.
- A move to Postgres 17 or later. Postgres 16 gets fixes until [November 9, 2028](https://www.postgresql.org/support/versioning).
- Many people's data. The household here is made up, with 490 transactions.

## Run it again

Unpack `embedded-postgres-binaries-linux-amd64-16.16.0.jar` from [Maven Central](https://repo1.maven.org/maven2/io/zonky/test/postgres/), then the `.txz` in it. Postgres refuses to run as root, so use an ordinary account:

```bash
bin/initdb -D DATA -U postgres --pwfile=FILE --auth=scram-sha-256 --encoding=UTF8 --locale=C.UTF-8
bin/pg_ctl -w -D DATA -o "-c listen_addresses=127.0.0.1 -c port=5650 -c unix_socket_directories=''" start
REDOUBT_DB_PORT=5650 uv run redoubt db setup
```

`FILE` holds the `POSTGRES_PASSWORD` of `.env`. The tests run in two halves at once and find the second server at the next port, so make another one on 5651. Then run `REDOUBT_REQUIRE_DB=1 REDOUBT_DB_PORT=5650` with `uv run python scripts/test_harness.py` and with `uv run pytest tests/finance`. The tests here ran with `fsync`, `synchronous_commit` and `full_page_writes` off in `postgresql.conf`, as on GitHub.
