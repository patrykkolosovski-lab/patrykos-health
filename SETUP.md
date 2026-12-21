# PatrykOS · Fitbit weekly reports for macOS

Open **Fitbit-Sample.html** to see a fictional week. No account is needed for the sample. This folder contains no credentials.

## Already connected in testing mode?

After moving your existing Google project to production, open **Renew Fitbit.command** from this folder on the same Mac. It reuses the desktop client information saved in Keychain. Sign in with the same account and review the three read-only permissions. You will not need to select the JSON again. Once approved, the tool checks the new grant through the same refresh flow used by the local job, then opens the report. Check `renewal.txt` and `status.txt` in the Health folder for results.

[Overview](https://patrykkolosovski-lab.github.io/patrykos-health/) · [Privacy policy](https://patrykkolosovski-lab.github.io/patrykos-health/privacy.html) · [Terms](https://patrykkolosovski-lab.github.io/patrykos-health/terms.html)

## One-time setup

You need a Mac with Python 3.10+ and a personal Google account linked to the Google Health phone app. Check that the app shows recent Fitbit readings. Keep the tracker syncing in the background.

1. In the [Google Cloud Console](https://console.cloud.google.com/projectcreate), create or select a dedicated personal project named PatrykOS Health. Enable the [Google Health API](https://console.cloud.google.com/apis/library/health.googleapis.com) in that project. No billing setup is part of this installer.
2. In [Google Auth Platform](https://console.cloud.google.com/auth/overview), set the app name and your own contact details. Select **External**. If testing, add the personal Google account you use for the tracker under **Audience → Test users**.
3. Under [Data Access](https://console.cloud.google.com/auth/scopes), add only these three Google Health API permissions and save.

   - `https://www.googleapis.com/auth/googlehealth.activity_and_fitness.readonly`
   - `https://www.googleapis.com/auth/googlehealth.sleep.readonly`
   - `https://www.googleapis.com/auth/googlehealth.health_metrics_and_measurements.readonly`

4. Under [Clients](https://console.cloud.google.com/auth/clients), create an OAuth client of type **Desktop app**. Download its JSON privately to your Mac. Never paste its contents into chat.
5. For unattended use, review the [Audience](https://console.cloud.google.com/auth/audience) settings. External apps in Testing get a refresh token lasting **seven days**. For recurring access, use an appropriate In production configuration for your personal app, meet any Google requirements and authorize again after changing the status. Keep the client private. Only approve the project and read-only permissions you recognize.
6. Double-click **Connect Fitbit.command** in the original folder on your Mac. Review the disclosure, enter **y**, select the downloaded JSON in the file picker, and grant access in Google's browser window. The installer uses your Python to create a private environment, installs Google OAuth, Requests and Keyring from PyPI, then tries to open your first completed report. If macOS blocks a downloaded copy, review the scripts and use the original folder on the Desktop.

## Weekly routine

When the Desktop/GYM folder exists, the app also attempts to copy each dated HTML report there. These additional copies must be removed separately if you clear your data. A failed Desktop copy leaves the private backup intact.


The Mac checks for a missing report at login, hourly, and on Monday at 07:15 Mac local time. Each new Monday–Sunday week becomes eligible at 07:00 Warsaw time the next Monday. Once a report exists it skips further downloads, except for a retry if Sunday was missing or a metric failed. If the Mac is asleep, it can catch up on wake. Open **Open Latest Report.command** to refresh immediately after a delayed sync. The installer does not create a ChatGPT task. If you choose to set one up separately, it needs access to the summary file.

## Data handling and removal

The software requests only read access. It queries Google Health's Google wearables source, which can include a Pixel Watch alongside a Fitbit. It excludes manual logs. Raw responses are processed in memory. Google authorization is stored in macOS Keychain. Daily summaries for the latest 35-day window, sync status, and dated weekly HTML reports stay in `~/Library/Application Support/PatrykOS/Health`. The daily summaries in `latest.json` contain personal data. Only share them if you want to use an external service for further analysis. The local job does not email anyone. Files may be included in your Mac backups.

Use **Disconnect Fitbit.command** to remove the local scheduled job and saved token. Revoke the grant in [Google account connections](https://myaccount.google.com/connections), and pause or delete the ChatGPT task separately. To remove retained files after disconnecting, delete the Health folder above, your OAuth download, and any chat or saved copies you no longer want.

## Checks and troubleshooting

- Missing or sparse data can mean the tracker is still syncing, the device lacks a feature, or the account has limited permissions. Look in `status.txt` inside the Health folder. Reconnect after permission changes. With no readings for the entire week, a stale report will not be substituted.
- Each sleep record is assigned to its wake date. Exercise minutes count reported active session durations. Active minutes count moderate and vigorous movement. The two measures can overlap. Averages exclude unavailable readings. Dates use the wearable's recorded clock where supplied.
- Run `python3 -m unittest -v test_weekly` in the source folder with Requests installed for the offline tests.
- [Google Health setup](https://developers.google.com/health/setup) · [Google token expiration](https://developers.google.com/identity/protocols/oauth2#expiration) · [Google Health scopes](https://developers.google.com/health/scopes)
