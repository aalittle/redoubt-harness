"""Reading `.env`: the passwords in it are for this account only."""

import stat
from pathlib import Path

import pytest

from redoubt.db.settings import SettingsError, load_settings


@pytest.fixture
def env_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / ".env"
    path.write_text("REDOUBT_APP_PASSWORD=secret-one\n")
    monkeypatch.setenv("REDOUBT_ENV_FILE", str(path))
    monkeypatch.delenv("REDOUBT_APP_PASSWORD", raising=False)
    return path


@pytest.mark.parametrize("mode", [0o644, 0o640, 0o604, 0o620])
def test_a_password_file_that_others_can_open_is_made_private(
    env_file: Path, mode: int, capsys: pytest.CaptureFixture[str]
) -> None:
    env_file.chmod(mode)
    assert load_settings().password_for("redoubt_app") == "secret-one"
    assert stat.S_IMODE(env_file.stat().st_mode) == 0o600
    said = capsys.readouterr()
    assert "It is private now." in said.err and "secret-one" not in said.err + said.out
    load_settings()
    assert capsys.readouterr().err == ""  # said once


def test_it_refuses_when_the_file_cannot_be_made_private(
    env_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env_file.chmod(0o644)

    def refuse(*_: object, **__: object) -> None:
        raise PermissionError(1, "not yours")

    monkeypatch.setattr(Path, "chmod", refuse)
    with pytest.raises(SettingsError, match="chmod 600") as caught:
        load_settings()
    assert "secret-one" not in str(caught.value)


def test_no_password_file_is_fine(env_file: Path) -> None:
    env_file.unlink()
    load_settings()  # the environment may hold them, as in Docker
