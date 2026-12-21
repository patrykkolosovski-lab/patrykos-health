# Fitbit weekly health analysis

A Python app for macOS that turns Fitbit readings into a weekly HTML report. Compare sleep, activity and heart metrics from the last complete Monday–Sunday week with the previous week and the prior 28 days.

[Open the sample report](https://patrykkolosovski-lab.github.io/patrykos-health/Fitbit-Sample.html) · [Installation guide](SETUP.md) · [Privacy](https://patrykkolosovski-lab.github.io/patrykos-health/privacy.html)

![Four charts from the simulated report. Average sleep was 7h 32m, daily steps averaged 10,605 and Wednesday has a gap in heart rate variability.](docs/images/weekly-overview.svg)

For an offline preview, download [Fitbit-Sample.html](Fitbit-Sample.html) and open it in a browser. The file includes the charts, daily values and explanations. All readings in the sample and illustrations are synthetic.

## How missing data changes the analysis

Wednesday has no heart rate variability (HRV) reading in the sample. The chart leaves a gap and calculates the **58.0 ms** average from six days. A day with zero recorded steps still counts toward the step average.

![Coverage across five simulated weeks. Sleep, steps and resting heart rate have 35 readings each. HRV has 34 and exercise has 18.](docs/images/reading-coverage.svg)

Each filled cell marks a recorded day, Monday through Sunday. The highlighted week has four exercise readings. The previous week has only three, so the report omits the weekly change for exercise.

- **Weekly comparisons** require at least four readings per metric in each week. The 28-day comparison requires four in the current week and 14 in the baseline.
- **Sleep and HRV** are paired by date. The report compares average HRV on nights shorter than the median with average HRV on the remaining nights. This comparison cannot establish cause.

## Run the offline tests

Use Python 3.10 or later. The tests use simulated data and temporary files. They run without a Google account, Keychain access or a scheduled job.

```sh
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install 'requests>=2.32,<3'
python3 -m unittest -v test_weekly
```

[The test suite](test_weekly.py) covers week boundaries, overnight sleep, pagination, missing data and report creation.

## Connect a tracker on macOS

Follow [SETUP.md](SETUP.md) to create a Google desktop OAuth client and run **Connect Fitbit.command**. The app requests read-only access. Google sign-in returns to a temporary server on your Mac at `127.0.0.1`.

| Component | Responsibility |
| --- | --- |
| [fitbit.py](fitbit.py) | Reads 35 days from Google Health, aggregates activity and assigns main sleep to the local wake date. |
| [weekly_report.py](weekly_report.py) | Calculates comparisons and renders the self-contained HTML report with inline SVG charts. |
| [weekly.py](weekly.py) | Handles authorization, macOS Keychain storage, scheduling and local file output. |

The installed job runs independently of this checkout. It saves dated reports and daily summaries in `~/Library/Application Support/PatrykOS/Health`. If `~/Desktop/GYM` exists and is writable, it also receives a report copy. A separately configured ChatGPT task can read the summaries.

Keep personal reports, exports, OAuth files and tokens outside this repository. **Disconnect Fitbit.command** removes the local job and saved token. Existing reports remain on disk. See the [removal instructions](SETUP.md#data-handling-and-removal) for cleanup and revocation.
