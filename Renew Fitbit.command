#!/bin/zsh
set -eu
umask 077
cd "${0:A:h}"
base="$HOME/Library/Application Support/PatrykOS/Health"
if [[ ! -x "$base/venv/bin/python" || ! -f "$base/weekly.py" ]]; then
  echo 'Run Connect Fitbit.command first.'
  exit 1
fi
cat <<'TEXT'
PatrykOS Health · Renew Google access

Use the same Google Health account you linked before. The weekly report reads
activity, sleep and health metrics from your wearable. No write access is requested.
Your Mac saves weekly reports locally and keeps authorization in Keychain.
The separate ChatGPT task can process daily summaries for your weekly review.
Privacy policy https://patrykkolosovski-lab.github.io/patrykos-health/privacy.html
Terms https://patrykkolosovski-lab.github.io/patrykos-health/terms.html

You can cancel on the Google consent page.
TEXT
exec "$base/venv/bin/python" -E -s -B "$PWD/weekly.py" renew
