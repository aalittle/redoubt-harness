# Spike: Redoubt inside a Mac app

**Result: it works.** Python, Redoubt, Postgres and MLX run from one signed app, with no Docker and no developer tools. From nothing to a page with the made-up house took 13.7 seconds the first time and 10.7 the second. A database moves out of Docker with every row. Apple's notarizing was not tried: it needs a developer account. Measured on December 29, 2026, on one of GitHub's Macs (issue 341).

Three parts could have stopped it: the database, the model, and moving the data that is in Docker now.

## How it was tried

`scripts/mac_app/build.py` puts everything in one app and signs it under Apple's hardened runtime. `scripts/mac_app/main.py` runs inside it, starts each part as on a new Mac, and says what happened. `.github/workflows/mac-app.yml` does both on GitHub's Macs. It runs for a pull request that changes these files, and by hand.

The Mac was a virtual one with an M1, on macOS 26.7.

| Step, in a new person's folder | First time | Second time |
|---|---|---|
| Make the database's folder | 3.3 s | 1.2 s |
| Start the database | 0.3 s | 0.2 s |
| `redoubt db setup`, 61 changes | 2.8 s | 2.3 s |
| Add the sample app | 2.1 s | 1.9 s |
| Load the made-up house | 1.3 s | 1.3 s |
| Ask a question | 1.5 s | 1.4 s |
| Start the server and open the page | 2.5 s | 2.4 s |
| Generated Python in its sandbox | 0.05 s | 0.06 s |
| Start again after the database is killed | 0.5 s | 0.5 s |
| Remove the sample app, with a backup | 1.5 s | 1.5 s |

## The database, in a signed app: it works

- The Mac build of [zonky's Postgres 16.16](postgres-without-docker.md) needs no exception from the hardened runtime. It is cut to the 47 files that Redoubt needs: 97 MB, from 308.
- It opens no network port. Redoubt reaches it through a file in a folder that only this account can enter.
- It uses 45 MB of memory in all of its processes.
- The harness's tests pass on it, on macOS 15: 2,118 passed, none failed, 27 were skipped.
- **It can read the person's files.** As its superuser, which no query of Redoubt is, it read a letter in the home folder. In macOS's sandbox it could not, and every step above still worked. So the app should start it that way. Apple calls `sandbox-exec` deprecated, and generated Python already depends on it ([ADR 0024](../adr/0024-a-python-launcher-for-the-sandbox.md)).

## The model, under the hardened runtime: it works

MLX reached the graphics processor through Metal with no exception. A small model of 0.5 billion parameters loaded and answered in 8.2 seconds the first time and 4.7 the second. Redoubt's own model is too large for GitHub's Mac, so it was not tried.

## Moving a database out of Docker: it works

Measured on Linux, from Docker's Postgres to zonky's.

1. `redoubt db backup` and `db restore` moved 512 rows in 0.13 seconds.
2. A backup leaves out members' notes on purpose. They were copied from one database to the other as the superuser, in 0.02 seconds.
3. All 51 tables and views then held the same rows, apart from the times of the setup. Listing notes, adding one and asking a question worked.

## The download

| | |
|---|---|
| The app on disk | 555 MB: 390 for Python packages, 97 for Postgres, 68 for Python |
| Zip file | 185 MB, made in 22 s |
| Disk image | 174 MB, made in 3 minutes |

On macOS 15 the app is 488 MB, because MLX has a smaller file for it. The model comes on top.

The signature was still valid after the app was packed, moved and unpacked. macOS refuses to open it as a download, as expected: the signature names nobody. Apple's own check before notarizing gave these:

- The signature must come from a developer account.
- 93 warnings that programs and libraries are in `Contents/Resources`. They belong in `Contents/Frameworks` or `Contents/MacOS`.
- "One or more files in your application triggered an Xprotect error", with no file named. Whether that is GitHub's Mac or the app is not known.

## Not known

- **A slow first start on macOS 15.** In one run, the first start of the page's server printed nothing for 3 minutes, and the test ended it. The second and third starts on that Mac were quick, and so were all of them on macOS 26. macOS looking at each new file is a guess. The test now prints where the server waits if it happens again.
- Notarizing, and how the app opens on a Mac that never saw it.
- A Mac with an Intel processor, for which nothing was built.
- Redoubt's own model, and Mac hardware that is not virtual.

## What is left

| Issue | Size |
|---|---|
| #503 The app runs its own Postgres | large, 3 to 5 days |
| #508 Keep that Postgres out of a person's files | small, 1 day |
| #504 Open Redoubt from an icon, with no terminal | medium, 2 to 3 days |
| #505 Get the model from inside the app | medium, 2 to 3 days |
| #506 Move a database from Docker into the app | medium, 2 days |
| #507 Sign, notarize and publish | medium, 2 to 3 days, and an Apple developer account |

The sizes are estimates. Docker stays until there is an ADR that replaces it.
