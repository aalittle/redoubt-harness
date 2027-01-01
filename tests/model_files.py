"""The files that say how a model is written to: its tokenizer and its chat template.

They come with a downloaded model. scripts/get_templates.py gets them without the weights.
"""

import os
from pathlib import Path
from typing import Any, NoReturn

import pytest

from redoubt.providers.built_in import COMMAND_R7B, GEMMA_4_E4B

R7B_DIR = Path(os.environ.get("REDOUBT_MODEL_DIR", COMMAND_R7B.path))
GEMMA_DIR = Path(os.environ.get("REDOUBT_GEMMA_DIR", GEMMA_4_E4B.path))
# The template that Google publishes with Gemma. The one in GEMMA_DIR is a copy by others.
GOOGLES = Path(os.environ.get("REDOUBT_GOOGLES_TEMPLATE", "googles-chat_template.jinja"))


def absent(why: str) -> NoReturn:
    """Skip, or fail where REDOUBT_REQUIRE_TEMPLATES says that these tests are meant to run."""
    if os.environ.get("REDOUBT_REQUIRE_TEMPLATES"):
        pytest.fail(why)
    pytest.skip(why)


def tokenizer_in(folder: Path) -> Any:
    if not (folder / "tokenizer_config.json").exists():
        absent(f"no tokenizer files in {folder}")
    try:
        from transformers import AutoTokenizer  # pyright: ignore
    except ImportError:
        absent("transformers is not installed: add `--group templates` to `uv run`")
    return AutoTokenizer.from_pretrained(str(folder))
