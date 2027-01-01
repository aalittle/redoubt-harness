"""Get the files that say how each model is written to, without the weights: about 50 MB.

    uv run --group templates python scripts/get_templates.py FOLDER

Prints the settings that the tests of the prompts need. .github/workflows/prompts.yml uses it. On
a Mac with both models, the tests need only Google's own template from it.

The files of a model come from the copy that scripts/prepare.sh downloads, at the same revision.
Google's template is the newest, so that the check hears of a change that Google makes. No file goes
into this repository: Command R7B's are for non-commercial use.
"""

import re
import sys
from pathlib import Path

from huggingface_hub import hf_hub_download, snapshot_download  # pyright: ignore

PREPARE = Path(__file__).with_name("prepare.sh")
GOOGLE = "google/gemma-4-E4B-it"
SETTINGS = {"gemma-4-e4b": "REDOUBT_GEMMA_DIR", "command-r7b": "REDOUBT_MODEL_DIR"}


def copies(script: str) -> dict[str, tuple[str, str]]:
    """Each model's repository and revision, as scripts/prepare.sh has them."""
    found = re.findall(
        r'^    (\S+)\)\n.*?^      repo="(\S+)"\n      revision="([0-9a-f]{40})"',
        script,
        re.M | re.S,
    )
    return {model: (repo, revision) for model, repo, revision in found}


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    folder = Path(sys.argv[1]).resolve()
    for model, (repo, revision) in copies(PREPARE.read_text()).items():
        snapshot_download(
            repo,
            revision=revision,
            allow_patterns=["*.json", "*.jinja"],
            local_dir=folder / model,
        )
        print(f"{SETTINGS[model]}={folder / model}")
    googles = hf_hub_download(GOOGLE, "chat_template.jinja", local_dir=folder / "google")
    print(f"REDOUBT_GOOGLES_TEMPLATE={googles}")
    print("REDOUBT_REQUIRE_TEMPLATES=1")


if __name__ == "__main__":
    main()
