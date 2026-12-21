#!/bin/zsh
set -eu
umask 077
cd "${0:A:h}"
base="$HOME/Library/Application Support/PatrykOS/Health"
cat <<'TEXT'
PatrykOS  •  Weekly Fitbit report

This connects your synced Google Health account in read-only mode.
Activity and fitness provide steps, moderate + vigorous minutes, exercise and calories.
Sleep provides timing, minutes asleep and stages. Health metrics provide resting
heart rate, HRV, breathing rate and oxygen saturation where available.

The Mac stores a refresh token in Keychain, keeps the latest 35 days of daily
summaries and saves weekly HTML reports in Library/Application Support/PatrykOS/Health.
A local login job checks for a missing report hourly and fetches each completed
week on Mondays from 07:00 Warsaw time, or when the Mac is next available.
A scheduled ChatGPT task can read the daily summaries to explain trends in chat.
No GPS, nutrition, write access or raw sensor stream is requested.
Privacy policy https://patrykkolosovski-lab.github.io/patrykos-health/privacy.html
Terms https://patrykkolosovski-lab.github.io/patrykos-health/terms.html

Before starting, sync your tracker in Google Health. Have your Google desktop
OAuth JSON ready. See SETUP.md for the Google Cloud steps and how to disconnect.
TEXT
read -r "answer?Continue and select your Google OAuth file? [y/N] "
[[ "$answer" == 'y' || "$answer" == 'Y' ]] || exit 0
while true; do
  read -r "raw?Drag your downloaded JSON file here and press Return, or press Return to browse: "
  if [[ -z "$raw" ]]; then
    client=$(/usr/bin/osascript -e 'POSIX path of (choose file with prompt "Select your Google Desktop OAuth JSON")') || continue
  else
    client=${(Q)raw}
  fi
  if [[ -f "$client" && -r "$client" ]]; then break; fi
  echo "Cannot read that file. Try selecting it with Browse or dragging one file from Finder."
done
mkdir -p "$base"
chmod 700 "$base"
if [[ -x /opt/anaconda3/bin/python3 ]]; then py=/opt/anaconda3/bin/python3; else py=$(command -v python3); fi
"$py" -m venv "$base/venv"
"$base/venv/bin/python" -m pip install --disable-pip-version-check -q 'google-auth-oauthlib>=1.2,<2' 'keyring>=25,<27' 'requests>=2.32,<3'
cp fitbit.py weekly.py weekly_report.py "$base/"
"$base/venv/bin/python" "$base/weekly.py" connect "$client"
