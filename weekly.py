"""Generate one completed week's report on macOS, with a 28-day reference window."""
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta

from fitbit import HealthError, ZONE, SCOPES, last_monday, collect, request
from weekly_report import render_report, summarize

HOME = Path.home() / "Library/Application Support/PatrykOS/Health"
LABEL = "local.patrykos.fitbit-weekly"
PLIST = Path.home() / "Library/LaunchAgents" / (LABEL + ".plist")
TOKEN_URL = "https://oauth2.googleapis.com/token"


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
        file.write(data.encode() if isinstance(data, str) else data)
    os.replace(file.name, path)


def connect(client_json=None):
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.auth.transport.requests import AuthorizedSession
    from keyring.backends.macOS import Keyring
    if client_json is None:
        stored = Keyring().get_password(LABEL, "google")
        if not stored:
            raise HealthError("No previous connection. Use Connect Fitbit.command instead.")
        config = json.loads(stored)
    else:
        config = json.loads(Path(client_json).read_text()).get('installed', {})
    client = {k:config.get(k) for k in ('client_id','client_secret')}
    if not all(client.values()) or not client["client_id"].endswith(".apps.googleusercontent.com"):
        raise HealthError("Select the JSON file for a Google Desktop OAuth client.")
    client.update(auth_uri="https://accounts.google.com/o/oauth2/v2/auth", token_uri=TOKEN_URL)
    flow = InstalledAppFlow.from_client_config({"installed":client}, scopes=SCOPES,
                                               autogenerate_code_verifier=True)
    creds = flow.run_local_server(host='127.0.0.1', port=0, prompt='consent',
                                  timeout_seconds=360, authorization_prompt_message="Complete consent in your browser.",
                                  success_message="Return to Terminal to check the Fitbit sync.")
    if not creds.refresh_token:
        raise HealthError("Google did not grant offline access. Reconnect and allow read access.")
    if client_json is None and not set(SCOPES).issubset(creds.granted_scopes or creds.scopes or []):
        raise HealthError("The new grant is incomplete. Your saved connection was left unchanged.")
    session = AuthorizedSession(creds)
    try:
        request(session, "identity")
    except HealthError as e:
        raise HealthError(f"Google Health identity check failed ({e}). Check API enablement and sign in to Google Health on your phone with the same account.") from None
    # Retain only the Google-issued desktop config and refresh token in Keychain.
    Keyring().set_password(LABEL, "google", json.dumps({
        "client_id":creds.client_id, "client_secret":creds.client_secret,
        "refresh_token":creds.refresh_token, "token_uri":TOKEN_URL,
        "scopes":list(creds.granted_scopes or creds.scopes)}))
    if client_json is None:
        lifetime = flow.oauth2session.token.get("refresh_token_expires_in")
        write(HOME / "renewal.txt", datetime.now(ZONE).isoformat() +
              " Google consent renewed. " + (f"Refresh token lifetime in seconds = {int(lifetime)}" if lifetime
              else "Google gave no explicit refresh token lifetime."))
        print("Google consent renewed. Checking background access and refreshing your report.")
    return session


def session_from_keychain():
    from google.auth.transport.requests import AuthorizedSession
    from google.oauth2.credentials import Credentials
    from keyring.backends.macOS import Keyring
    stored = Keyring().get_password(LABEL, "google")
    if not stored:
        raise HealthError("No connection. Reopen Connect Fitbit.command.")
    return AuthorizedSession(Credentials(token=None, **json.loads(stored)))


def save_report(session, monday):
    days, warnings = collect(session, monday)
    html = render_report(days, monday)
    summary = summarize(days, monday)
    dest = HOME / "reports" / f"Fitbit-{monday}.html"
    write(dest, html)
    gym = Path.home() / "Desktop" / "GYM"
    if HOME == Path.home() / "Library/Application Support/PatrykOS/Health" and gym.is_dir():
        try:
            target = gym / dest.name
            write(target, html)
            dest = target
        except OSError:
            warnings.append("GYM copy failed. Check macOS Desktop access. The private report is still available.")
    # This file is the only handoff required by the scheduled ChatGPT task.
    data = {"source":"Google Health / google-wearables", "week_start":str(monday),
            "week_end":str(monday + timedelta(days=6)), "warnings":warnings,
            "created":datetime.now(ZONE).isoformat(), "summary":summary, "days":days}
    write(HOME / "latest.json", json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2))
    write(HOME / "status.txt", "Report ready for week of " + str(monday) + "\n" + "\n".join(warnings))
    return dest


def agent_config():
    return {"Label":LABEL,
            "ProgramArguments":[sys.executable, str(HOME / "weekly.py"), "auto"],
            "RunAtLoad":True, "StartInterval":3600,
            "StartCalendarInterval":{"Weekday":1, "Hour":7, "Minute":15},
            "ProcessType":"Background", "Umask":0o077}


def install_job():
    write(PLIST, plistlib.dumps(agent_config()))
    domain = f"gui/{os.getuid()}"
    subprocess.run(["launchctl","bootout",domain + "/" + LABEL], capture_output=True)
    subprocess.run(["launchctl","bootstrap",domain,str(PLIST)],check=True)


def due(now):
    monday = last_monday(now.date())
    if now.weekday() == 0 and now.hour < 7:
        return False
    try:
        current = json.loads((HOME / "latest.json").read_text())
        if current["week_start"] == str(monday):
            # One later refresh when a Monday morning sync missed Sunday.
            if str(monday+timedelta(days=6)) not in current["days"] or current["warnings"]:
                created = datetime.fromisoformat(current["created"])
                return created.weekday() == 0 and created.hour < 12 and now.hour >= 12
            return False
    except (OSError, ValueError, KeyError):
        pass
    return True


def main():
    os.umask(0o077)
    now = datetime.now(ZONE)
    command = sys.argv[1]
    if command == "auto" and not due(now):
        return
    if command == "disconnect":
        from keyring.backends.macOS import Keyring
        subprocess.run(["launchctl","bootout",f"gui/{os.getuid()}/{LABEL}"], capture_output=True)
        PLIST.unlink(missing_ok=True)
        keyring = Keyring()
        if keyring.get_password(LABEL,"google"):
            keyring.delete_password(LABEL,"google")
        print("Local sync removed. Revoke PatrykOS access at https://myaccount.google.com/connections and pause the ChatGPT task. Existing reports are preserved.")
        return
    if command == "connect":
        session = connect(sys.argv[2])
    elif command == "renew":
        connect()
        # Verify the same saved grant and refresh path used by the installed weekly job.
        session = session_from_keychain()
    elif command in ("auto","refresh"):
        session = session_from_keychain()
    else:
        raise HealthError("Choose connect, renew, auto, refresh or disconnect.")
    try:
        dest = save_report(session, last_monday(now.date()))
    except HealthError as e:
        if command == "connect" and str(e).startswith("No current-week readings."):
            install_job()
            print("Google account linked. No report yet. The local job will retry automatically.")
        raise
    if command == "connect":
        install_job()
        print("Connected. The weekly sync is installed. Reports appear here:", dest.parent)
    if command in ("connect", "refresh", "renew"):
        subprocess.run(["open", str(dest)])
    else:
        subprocess.run(["osascript","-e",'display notification "Your weekly Fitbit report is ready." with title "PatrykOS"'])


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Never log OAuth redirects, credentials or response bodies.
        msg = str(exc) if isinstance(exc, HealthError) else (
            type(exc).__name__ + ". Check internet access and Google permissions, then reopen Connect Fitbit.command.")
        print(msg, file=sys.stderr)
        write(HOME / "status.txt", datetime.now(ZONE).isoformat() + " " + msg)
        sys.exit(1)
