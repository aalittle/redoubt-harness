#!/usr/bin/env bash
# Download everything Redoubt needs, once, while you are online. After this and the setup steps in
# README.md, it works with networking off.
#
#   scripts/prepare.sh                 asks which model to use, if there is none yet
#   scripts/prepare.sh gemma-4-e4b     gets this model if it is missing, and uses it from then on
#   scripts/prepare.sh command-r7b     the same for this one
#
# Safe to run again: it skips a model that is already there, and continues a download that stopped.
set -eu
cd "$(dirname "$0")/.."

models="$HOME/.redoubt/models"

stop() { echo "error: $1" >&2; exit 1; }

# Everything about one model. `src/redoubt/providers/built_in.py` has the same names and sizes.
# `weights` has a line for each file: its sha256 and its name.
describe() {
  case "$1" in
    gemma-4-e4b)
      label="Gemma 4 E4B"
      size="6.86 GB"
      folder="gemma-4-E4B-it-MLX-4bit"
      repo="lmstudio-community/gemma-4-E4B-it-MLX-4bit"
      revision="ce713a0013bb7090305edfb8e3773a07ccae35c1"
      weights="e58e5ed66324cdc0ce22f51d4d71a9b2db8c24f666278d1b71c3440a18c0f163 model-00001-of-00002.safetensors
5ae9ab6d6e86dd4d8f7eb6957eb7ad151121431df3855516e89c185824d640cf model-00002-of-00002.safetensors"
      licence="Its licence is Apache 2.0. Commercial use is allowed.
  https://www.apache.org/licenses/LICENSE-2.0"
      ;;
    command-r7b)
      label="Command R7B"
      size="4.54 GB"
      folder="c4ai-command-r7b-12-2024-4bit"
      repo="mlx-community/c4ai-command-r7b-12-2024-4bit"
      revision="2ae601b3d780410caacd2148c6c96e620144f22d"
      weights="6fcb4d3d36ffca707b077112687e5294d0787d63d5ba1a11e1a06f57fe400ddd model.safetensors"
      licence="Its licence is CC-BY-NC 4.0, plus Cohere's acceptable use policy. You may not use it commercially.
  https://creativecommons.org/licenses/by-nc/4.0/
  https://docs.cohere.com/docs/c4ai-acceptable-use-policy"
      ;;
    *) stop "there is no model named $1. There are gemma-4-e4b and command-r7b" ;;
  esac
  model="$models/$folder"
}

[ $# -le 1 ] || stop "give one model, or none"
wanted="${1:-}"
[ -z "$wanted" ] || describe "$wanted"

[ "$(uname -s) $(uname -m)" = "Darwin arm64" ] || stop "the local model needs an Apple Silicon Mac"
command -v uv >/dev/null || stop "uv is not installed. See https://docs.astral.sh/uv/"
command -v docker >/dev/null || stop "Docker is not installed. Docker Desktop is one way to get it"
docker info >/dev/null 2>&1 || stop "Docker is not running. Start it, then run this again"

if [ -z "$wanted" ]; then
  # With a model already here, nothing is asked and the choice stays as it is.
  here=""
  for one in gemma-4-e4b command-r7b; do
    describe "$one"
    if [ -f "$model/config.json" ]; then
      echo "$label is already in $model."
      here=yes
    else
      missing="$one"
    fi
  done
  choice="$HOME/.redoubt/model.json"
  if [ -z "$here" ] && grep -q '"port"' "$choice" 2>/dev/null; then
    echo "A model of another program is chosen, so none is downloaded. To get one: scripts/prepare.sh gemma-4-e4b"
  elif [ -z "$here" ]; then
    cat <<TEXT
Which model should answer? It runs on this Mac, and you can change it later in Settings.

  1  Gemma 4 E4B (recommended). 6.86 GB to download, about 6.1 GB of memory.
     Commercial use is allowed. Faster, and right more often in most of Redoubt's tests.
  2  Command R7B. 4.54 GB to download, about 5.5 GB of memory.
     Not for commercial use. Slower, and right less often in most of the tests.

TEXT
    printf 'Type 1 or 2: '
    read -r answer || answer=""
    case "$answer" in
      1) wanted=gemma-4-e4b ;;
      2) wanted=command-r7b ;;
      *) stop "nothing was downloaded" ;;
    esac
    describe "$wanted"
  elif [ -n "${missing:-}" ]; then
    echo "To get the other one too: scripts/prepare.sh $missing"
    # Without a choice, Command R7B answers. If it isn't here, an earlier run stopped too soon.
    if [ "$missing" = command-r7b ] && [ ! -e "$choice" ]; then
      wanted=gemma-4-e4b
      describe "$wanted"
    fi
  fi
fi

need_model=false
if [ -n "$wanted" ]; then
  if [ -f "$model/config.json" ]; then
    echo "$label is already in $model."
  else
    need_model=true
    cat <<TEXT

$label, 4-bit, is a $size download, kept in
$model

$licence

TEXT
  fi
fi
echo "Python packages, the web page's packages and the Postgres image come too, if they are missing."
if $need_model; then
  printf 'Type "yes" to accept the licence and start: '
  read -r answer || answer=""
  [ "$answer" = "yes" ] || stop "nothing was downloaded"
fi

echo "==> Python packages"
uv sync --locked
echo "==> web page"
uv run --locked python web/build.py
echo "==> Postgres image"
docker pull postgres:16

if $need_model; then
  echo "==> model"
  # Into a folder of its own, so that half a download is never taken for the model.
  partial="$model.partial"
  mkdir -p "$partial"
  uv run --locked hf download "$repo" --revision "$revision" --local-dir "$partial"
  while read -r sha256 file; do
    found="$(shasum -a 256 "$partial/$file" | cut -d ' ' -f 1)"
    [ "$found" = "$sha256" ] || stop "the model in $partial is not the one Redoubt was measured with. Delete that folder, then run this again"
  done <<TEXT
$weights
TEXT
  echo "$revision" > "$partial/REVISION"
  mv "$partial" "$model"
fi
if [ -n "$wanted" ]; then
  uv run --locked redoubt model use "$wanted"
fi
echo "Ready. Next: the setup steps in README.md. From here on nothing needs the network."
