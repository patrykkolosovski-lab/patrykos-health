#!/bin/zsh
set -eu
base="$HOME/Library/Application Support/PatrykOS/Health"
if [[ ! -x "$base/venv/bin/python" ]]; then
  echo 'Run Connect Fitbit.command first.'
  exit 1
fi
"$base/venv/bin/python" "$base/weekly.py" refresh
