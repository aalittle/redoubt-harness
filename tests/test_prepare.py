"""scripts/prepare.sh, with stand-ins for the programs that would download things."""

import os
import re
import subprocess
from pathlib import Path

import pytest

from redoubt.providers.built_in import BUILT_IN, COMMAND_R7B, GEMMA_4_E4B, BuiltIn

SCRIPT = Path(__file__).parents[1] / "scripts" / "prepare.sh"
SUMS = dict(
    (name, sha)
    for sha, name in re.findall(r"\b([0-9a-f]{64}) (\S+\.safetensors)", SCRIPT.read_text())
)
UV = """#!/bin/sh
echo "uv $*" >> "$LOG"
while [ $# -gt 0 ]; do
  if [ "$1" = --local-dir ]; then
    for file in config.json $FILES; do echo x > "$2/$file"; done
  fi
  shift
done
"""
# Says the right sum for each file, except for the one that is named in BAD.
SHASUM = '#!/bin/sh\nfile=$(basename "$3")\ncase "$file" in\n  $BAD) echo wrong ;;\n'
SHASUM += "".join(f'  {name}) echo "{sha}  file" ;;\n' for name, sha in SUMS.items()) + "esac\n"


@pytest.fixture
def home(tmp_path: Path) -> Path:
    (tmp_path / "bin").mkdir()
    return tmp_path


def prepare(home: Path, answer: str, *given: str, bad: str = "-") -> tuple[int, str, list[str]]:
    """The exit code, what was printed, and which programs ran."""
    stubs = {
        "uv": UV,
        "docker": '#!/bin/sh\necho "docker $*" >> "$LOG"\n',
        "uname": '#!/bin/sh\n[ "$1" = -s ] && echo Darwin || echo arm64\n',
        "shasum": SHASUM,
    }
    for name, text in stubs.items():
        (home / "bin" / name).write_text(text)
        (home / "bin" / name).chmod(0o755)
    log = home / "log"
    log.write_text("")
    path = f"{home / 'bin'}{os.pathsep}/usr/bin{os.pathsep}/bin"
    env = {"HOME": str(home), "PATH": path, "LOG": str(log), "BAD": bad, "FILES": " ".join(SUMS)}
    done = subprocess.run(
        [str(SCRIPT), *given], input=answer, capture_output=True, text=True, env=env
    )
    return done.returncode, done.stdout + done.stderr, log.read_text().splitlines()


def folder(home: Path, model: BuiltIn) -> Path:
    return home / ".redoubt" / "models" / model.folder


def chosen(ran: list[str]) -> list[str]:
    return [line.split()[-1] for line in ran if "redoubt model use" in line]


@pytest.mark.parametrize("answer", ["", "3\n", "yes\n", "1\n", "1\nno\n", "2\n", "2\ny\n"])
def test_nothing_is_downloaded_without_a_choice_and_a_yes(home: Path, answer: str) -> None:
    code, said, ran = prepare(home, answer)
    assert code == 1
    # Both are described before anything is asked.
    question = said.split("Type 1 or 2")[0]
    assert "4.54 GB" in question and "Not for commercial use" in question
    assert "6.86 GB" in question and "Commercial use is allowed" in question
    assert ran == ["docker info"]
    assert not (home / ".redoubt").exists()


@pytest.mark.parametrize(
    ("answer", "model", "revision", "licence"),
    [
        ("1", GEMMA_4_E4B, "ce713a0013bb7090305edfb8e3773a07ccae35c1", "Apache 2.0"),
        ("2", COMMAND_R7B, "2ae601b3d780410caacd2148c6c96e620144f22d", "CC-BY-NC 4.0"),
    ],
)
def test_the_one_that_is_picked_is_downloaded_and_used(
    home: Path, answer: str, model: BuiltIn, revision: str, licence: str
) -> None:
    code, said, ran = prepare(home, f"{answer}\nyes\n")
    assert code == 0, said
    assert licence in said.split('Type "yes"')[0]
    assert "docker pull postgres:16" in ran
    (download,) = [line for line in ran if "hf download" in line]
    assert f"--revision {revision}" in download
    assert (folder(home, model) / "config.json").is_file()
    assert (folder(home, model) / "REVISION").read_text().strip() == revision
    assert chosen(ran) == [model.id]
    assert ran.index(download) < len(ran) - 1  # chosen only once it is there


@pytest.mark.parametrize("bad", SUMS)
def test_a_different_model_is_not_installed(home: Path, bad: str) -> None:
    """Each file of the weights is checked, not only the first."""
    model = COMMAND_R7B if bad == "model.safetensors" else GEMMA_4_E4B
    code, said, ran = prepare(home, "yes\n", model.id, bad=bad)
    assert code == 1 and "not the one" in said
    assert not folder(home, model).exists() and chosen(ran) == []


def test_a_model_that_is_there_is_left_alone_and_so_is_the_choice(home: Path) -> None:
    prepare(home, "2\nyes\n")
    code, said, ran = prepare(home, "")
    assert code == 0
    assert not any("hf download" in line for line in ran) and chosen(ran) == []
    assert "scripts/prepare.sh gemma-4-e4b" in said


def test_the_other_one_can_be_added_by_name(home: Path) -> None:
    prepare(home, "2\nyes\n")
    code, _, ran = prepare(home, "yes\n", "gemma-4-e4b")
    assert code == 0 and chosen(ran) == ["gemma-4-e4b"]
    assert all((folder(home, model) / "config.json").is_file() for model in BUILT_IN.values())
    code, _, ran = prepare(home, "", "command-r7b")  # back again, with nothing to download
    assert code == 0 and chosen(ran) == ["command-r7b"]
    assert not any("hf download" in line for line in ran)


def test_an_unknown_name_does_nothing(home: Path) -> None:
    code, said, ran = prepare(home, "yes\n", "gemma")
    assert code == 1 and "no model named gemma" in said and ran == []


def test_the_script_and_the_page_say_the_same_of_each_model() -> None:
    script = SCRIPT.read_text()
    assert len(SUMS) == 3
    for model in BUILT_IN.values():
        block = script.split(f"    {model.id})\n")[1].split(";;")[0]
        assert f'label="{model.label}"' in block
        assert f'size="{model.download}"' in block
        assert f'folder="{model.folder}"' in block
        assert f"{model.label}" in script.split("Which model should answer?")[1]
        assert f"{model.download} to download, {model.memory} of memory" in script


def test_a_run_that_stopped_before_it_chose_is_finished_by_the_next(home: Path) -> None:
    """Without a choice Command R7B answers, and here it was never downloaded."""
    prepare(home, "1\nyes\n")  # the stand-in for `redoubt model use` writes no choice
    code, _, ran = prepare(home, "")
    assert code == 0 and chosen(ran) == ["gemma-4-e4b"]
    (home / ".redoubt" / "model.json").write_text('{"built_in":"gemma-4-e4b"}')
    assert chosen(prepare(home, "")[2]) == []


def test_someone_who_uses_another_program_is_asked_nothing(home: Path) -> None:
    (home / ".redoubt").mkdir()
    (home / ".redoubt" / "model.json").write_text('{"model":"mini","port":1234}')
    code, said, ran = prepare(home, "")
    assert code == 0 and "docker pull postgres:16" in ran
    assert not any("hf download" in line for line in ran) and chosen(ran) == []
    assert "scripts/prepare.sh gemma-4-e4b" in said
