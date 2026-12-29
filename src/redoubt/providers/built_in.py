"""The models that Redoubt runs itself, and what a person needs to know to pick one.

`scripts/prepare.sh` downloads them, and has the same names, folders and sizes.
tests/test_prepare.py checks that the two agree.
"""

import shlex
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

ModelId = Literal["command-r7b", "gemma-4-e4b"]


@dataclass(frozen=True)
class BuiltIn:
    id: ModelId
    label: str
    provider: str  # its name in a trace
    folder: str
    download: str
    memory: str
    licence: str
    known_for: str  # how it did in the tests of a large app, in one sentence

    @property
    def path(self) -> Path:
        return Path.home() / ".redoubt" / "models" / self.folder

    @property
    def downloaded(self) -> bool:
        return (self.path / "config.json").is_file()


COMMAND_R7B = BuiltIn(
    id="command-r7b",
    label="Command R7B",
    provider="mlx:command-r7b-4bit",
    folder="c4ai-command-r7b-12-2024-4bit",
    download="4.54 GB",
    memory="about 5.5 GB",
    licence="Not for commercial use (CC-BY-NC 4.0, and the acceptable use policy of Cohere).",
    known_for="Slower, and right less often in most of the tests that Redoubt comes with.",
)
GEMMA_4_E4B = BuiltIn(
    id="gemma-4-e4b",
    label="Gemma 4 E4B",
    provider="mlx:gemma-4-e4b-4bit",
    folder="gemma-4-E4B-it-MLX-4bit",
    download="6.86 GB",
    memory="about 6.1 GB",
    licence="Commercial use is allowed (Apache 2.0).",
    known_for="Faster, and right more often in most of the tests that Redoubt comes with.",
)


def command_to_get(model: BuiltIn) -> str:
    """What to type in a terminal to download it, from any folder. "" for a copy of Redoubt that
    came without the script."""
    folder = Path(__file__).resolve().parents[3]
    if not (folder / "scripts" / "prepare.sh").is_file():
        return ""
    return f"cd {shlex.quote(str(folder))} && scripts/prepare.sh {model.id}"


BUILT_IN: dict[ModelId, BuiltIn] = {one.id: one for one in (GEMMA_4_E4B, COMMAND_R7B)}
# What answers when nobody chose. Changing it would change the model under people who never asked.
DEFAULT = COMMAND_R7B
