#!/bin/zsh
set -eu
umask 077
cd "${0:A:h}"
base="$HOME/Library/Application Support/PatrykOS/Health"
gym="$HOME/Desktop/GYM"
[[ -d "$base/reports" && -d "$gym" && -f "$base/weekly.py" ]] || { echo "Check your Fitbit installation and Desktop/GYM folder."; exit 1; }
"$base/venv/bin/python" -B -c 'from pathlib import Path; compile(Path("weekly.py").read_text(),"weekly.py","exec")'
for report in "$base"/reports/Fitbit-*.html(N); do
  target="$gym/${report:t}"
  if [[ -e "$target" ]]; then
    cmp -s "$report" "$target" || { echo "A different report already exists at $target. Rename it before continuing."; exit 1; }
  else
    cp -n "$report" "$target"
    cmp "$report" "$target"
  fi
done
cp -n "$base/weekly.py" "$base/weekly.before-gym.py"
temp=$(mktemp "$base/weekly.py.XXXXXX")
cp weekly.py "$temp"
mv "$temp" "$base/weekly.py"
cmp weekly.py "$base/weekly.py"
echo "GYM copies enabled. Private backup reports retained."
open "$gym"
