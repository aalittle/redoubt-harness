"""What runs inside the spike's Mac app: each part that could stop it, timed, one line each.

This is not the app. It starts the parts as an app would on a new Mac, and says what happened. See
docs/spikes/mac-app.md.
"""

import faulthandler
import json
import os
import re
import secrets
import signal
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path

RESOURCES = Path(__file__).resolve().parent
sys.path.insert(0, str(RESOURCES / "packages"))
PG = RESOURCES / "postgres"
HOME = Path.home() / ".redoubt"
DATA, RUN = HOME / "database", HOME / "run"
FAILED: list[str] = []
PATIENCE = 90  # seconds, for one program. A step that hangs longer ends the run and says where


def step(name: str, run: Callable[[], object]) -> object:
    started = time.monotonic()
    print(f"now: {name}", flush=True)
    faulthandler.dump_traceback_later(2 * PATIENCE, exit=True)
    try:
        said = run()
        ok = True
    except Exception as error:
        said, ok = f"{type(error).__name__}: {error}", False
        FAILED.append(name)
        traceback.print_exc()
    took = round(time.monotonic() - started, 2)
    line = {"step": name, "ok": ok, "seconds": took, "said": said}
    print("RESULT " + json.dumps(line), flush=True)
    return said


def call(*args: str | Path, env: dict[str, str] | None = None) -> str:
    done = subprocess.run(
        [str(one) for one in args], capture_output=True, text=True, env=env, timeout=PATIENCE
    )
    if done.returncode != 0:
        raise RuntimeError(f"{args[0]} ended with {done.returncode}: {done.stderr[-1500:]}")
    return done.stdout


def fenced(command: list[str | Path]) -> list[str | Path]:
    """The server inside macOS's own sandbox. It may do all that it needs, and may not read or
    write the person's files outside its own folder."""
    if "--fenced" not in sys.argv:
        return command
    own = " ".join(f'(subpath "{one.resolve()}")' for one in (DATA, RUN, PG))
    home = Path.home().resolve()
    profile = (
        f'(version 1)(allow default)(deny file-read* file-write* (subpath "{home}"))'
        f"(allow file-read* file-write* {own})"
        f'(allow file-read-metadata (subpath "{home}"))(deny process-exec* (subpath "/bin")'
        ' (subpath "/usr/bin"))(allow process-exec (literal "/bin/sh") (literal "/bin/bash"))'
    )
    return ["/usr/bin/sandbox-exec", "-p", profile, *command]


def make_database() -> str:
    HOME.mkdir(mode=0o700, exist_ok=True)
    for folder in (DATA, RUN):
        folder.mkdir(mode=0o700, exist_ok=True)
    names = ("POSTGRES", "REDOUBT_OWNER", "REDOUBT_APP", "REDOUBT_MAINT", "REDOUBT_ASK")
    words = {f"{name}_PASSWORD": secrets.token_hex(24) for name in names}
    file = HOME / "env"
    file.write_text("".join(f"{name}={value}\n" for name, value in words.items()))
    file.chmod(0o600)
    first = RUN / "first"
    first.write_text(words["POSTGRES_PASSWORD"])
    first.chmod(0o600)
    call(
        *fenced([PG / "bin" / "initdb", "-D", DATA, "-U", "postgres", f"--pwfile={first}"]),
        *("--auth=scram-sha-256", "--encoding=UTF8", "--locale=en_US.UTF-8"),
    )
    first.unlink()
    return call(PG / "bin" / "postgres", "--version").strip()


def start_database() -> str:
    """No network port: only a file that this account alone can reach."""
    options = f"-c listen_addresses='' -c unix_socket_directories='{RUN}'"
    tries = 0
    while True:
        tries += 1
        try:
            log = RUN / "log"
            call(
                *fenced(
                    [PG / "bin" / "pg_ctl", "-w", "-D", DATA, "-l", log, "-o", options, "start"]
                )
            )
            return f"{tries} tries"
        except RuntimeError:
            if tries == 20:
                print((RUN / "log").read_text()[-2000:], file=sys.stderr)
                raise
            time.sleep(0.25)


def environment() -> dict[str, str]:
    return {
        "HOME": str(Path.home()),
        "PATH": "/usr/bin:/bin",
        "LANG": "en_US.UTF-8",
        "REDOUBT_ENV_FILE": str(HOME / "env"),
        "REDOUBT_DB_HOST": str(RUN),
    }


CLI = (
    "import sys; sys.path.insert(0, sys.argv.pop(1));"
    "from redoubt.cli import main; sys.exit(main(sys.argv[1:]))"
)


def command(*args: str) -> list[str]:
    return [sys.executable, "-I", "-B", "-u", "-c", CLI, str(RESOURCES / "packages"), *args]


def redoubt(*args: str) -> str:
    return call(*command(*args), env=environment()).strip()


def kill_and_start() -> str:
    os.kill(int((DATA / "postmaster.pid").read_text().split()[0]), signal.SIGKILL)
    return start_database()


def memory() -> str:
    pid = (DATA / "postmaster.pid").read_text().split()[0]
    lines = call("/bin/ps", "-axo", "pid=,ppid=,rss=").splitlines()
    rows = [line.split() for line in lines]
    used = sum(int(rss) for own, parent, rss in rows if pid in (own, parent))
    return f"{used // 1024} MB in all of its processes"


def reads_the_persons_files() -> str:
    """As the superuser, which no query of Redoubt is. A hole in Postgres could do this."""
    os.environ.update(environment())
    from redoubt.db.settings import load_settings

    secret = Path.home() / "letter.txt"
    secret.write_text("private")
    with load_settings().connect("postgres", database="postgres") as conn:
        try:
            conn.execute("select pg_read_file(%s)", (str(secret),))
        except Exception as error:
            return f"no: {error}"
    return "yes"


def page() -> str:
    """As a browser opens it: the link, the cookie that it gives, then the page."""
    started = time.monotonic()
    server = subprocess.Popen(
        [sys.executable, "-X", "faulthandler", *command("web", "--port", "8399")[1:]],
        env=environment(),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    assert server.stdout is not None
    # A server that says nothing for this long prints where it is, and ends.
    late = threading.Timer(PATIENCE, server.send_signal, [signal.SIGABRT])
    late.start()
    said, link = "", None
    try:
        for line in server.stdout:
            said += line
            if link := re.search(r"http://127\.0\.0\.1:8399/\S*", line):
                break
        late.cancel()
        if link is None:
            raise RuntimeError(said[-6000:])
        printed = time.monotonic() - started
        browser = urllib.request.build_opener(urllib.request.HTTPCookieProcessor())
        for _ in range(100):
            try:
                with browser.open(link.group(), timeout=10) as answer:
                    size = len(answer.read())
                    return f"{answer.status}, {size} bytes. Its link came after {printed:.1f} s"
            except urllib.error.HTTPError:
                raise
            except OSError:
                time.sleep(0.1)
        raise RuntimeError("the server took no connection")
    finally:
        late.cancel()
        server.kill()
        server.wait(10)


def generated_python() -> str:
    from redoubt.sandbox import run_python

    result = run_python("print(sum(range(10)))", b"x")
    return f"{result.ended}: {result.output.strip()} {result.error.strip()[-600:]}"


def metal() -> str:
    import mlx.core as mx

    one = mx.random.normal((1024, 1024))
    mx.eval(one @ one)
    return f"{mx.default_device()}, {mx.device_info()['device_name']}"


def small_model(folder: str) -> str:
    from mlx_lm import generate, load

    loaded = load(folder)
    model, tokenizer = loaded[0], loaded[1]
    prompt = tokenizer.apply_chat_template(
        [{"role": "user", "content": "Name three fruits."}], add_generation_prompt=True
    )
    started = time.monotonic()
    said = generate(model, tokenizer, prompt=prompt, max_tokens=40)
    return f"{said!r}, {time.monotonic() - started:.1f} s"


def main() -> int:
    if "--model" in sys.argv:
        step("Metal, through MLX", metal)
        step("a small model answers", lambda: small_model(sys.argv[sys.argv.index("--model") + 1]))
        return bool(FAILED)
    step("make the database's folder", make_database)
    step("start the database", start_database)
    try:
        step("redoubt db setup", lambda: redoubt("db", "setup").splitlines()[-1])
        [app] = (RESOURCES / "apps").glob("*.whl")
        step(
            "add the sample app", lambda: redoubt("app", "add", str(app), "--yes").splitlines()[-1]
        )
        step("load the made-up house", lambda: redoubt("house", "load")[-200:])
        step("ask a question", lambda: redoubt("ask", "What is overdue?")[:300])
        step("open the page", page)
        step("generated Python in its sandbox", generated_python)
        step("the database's memory", memory)
        step("the database can read my files", reads_the_persons_files)
        step("start again after a crash", kill_and_start)
        step("ask again", lambda: len(redoubt("ask", "What is overdue?")))
        step("remove the app", lambda: redoubt("app", "remove", "home_maintenance", "--yes")[-60:])
    finally:
        step(
            "stop the database",
            lambda: call(PG / "bin" / "pg_ctl", "-D", DATA, "-m", "fast", "stop"),
        )
    return bool(FAILED)


if __name__ == "__main__":
    sys.exit(main())
