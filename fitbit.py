"""Read-only Google Health v4 client for Fitbit / Google wearable daily data."""
from datetime import date, datetime, timedelta, timezone
from math import isfinite
import time
from zoneinfo import ZoneInfo
import requests

ZONE = ZoneInfo("Europe/Warsaw")
BASE = "https://health.googleapis.com/v4/users/me/"
FAMILY = "users/me/dataSourceFamilies/google-wearables"
SCOPES = ["https://www.googleapis.com/auth/googlehealth." + s + ".readonly"
          for s in ("activity_and_fitness", "sleep", "health_metrics_and_measurements")]
DAILY = {
    "daily-resting-heart-rate": ("beatsPerMinute", "resting_hr"),
    "daily-heart-rate-variability": ("averageHeartRateVariabilityMilliseconds", "hrv"),
    "daily-oxygen-saturation": ("averagePercentage", "spo2"),
    "daily-respiratory-rate": ("breathsPerMinute", "breathing_rate")
}
ROLLUP = {"steps": ("countSum", "steps"), "total-calories": ("kcalSum", "calories"),
          "active-minutes": (None, "active_minutes")}


def last_monday(today):
    return today - timedelta(days=today.weekday() + 7)


def iso(value):
    return date(int(value['year']), int(value['month']), int(value['day'])).isoformat()


def civil(d):
    return {"date": {"year": d.year, "month": d.month, "day": d.day}}


def local(interval, end):
    stamp = datetime.fromisoformat(interval[end+"Time"].replace("Z", "+00:00"))
    offset = interval.get(end+"UtcOffset")
    tz = timezone(timedelta(seconds=float(offset[:-1]))) if offset else ZONE
    return stamp.astimezone(tz)


def num(x):
    value = float(x)
    if not isfinite(value) or value < 0:
        raise ValueError("Invalid measurement")
    return int(value) if value.is_integer() else value


def parse(slug, entry):
    words = slug.split("-")
    key = words[0] + "".join(w.title() for w in words[1:])
    v = entry.get(key)
    if not v:
        return None, {}
    if slug in ROLLUP:
        field, target = ROLLUP[slug]
        if field:
            value = v.get(field)
        else:
            levels = v.get("activeMinutesRollupByActivityLevel", [])
            value = sum(num(r["activeMinutesSum"]) for r in levels
                        if r.get("activityLevel") in ("MODERATE", "VIGOROUS")) if levels else None
        return iso(entry["civilStartTime"]["date"]), {target: num(value)} if value is not None else {}
    if slug in DAILY:
        field, target = DAILY[slug]
        return iso(v["date"]), {target: num(v[field])} if field in v else {}
    interval = v["interval"]
    start = local(interval, "start")
    if slug == "exercise":
        duration = v.get('activeDuration')
        if not duration:
            return None, {}
        return start.date().isoformat(), {"exercise_minutes": num(duration[:-1]) / 60}
    if not v.get("metadata", {}).get("mainSleep"):
        return None, {}
    end = local(interval, "end")
    summary = v.get("summary", {})
    if not summary.get("minutesAsleep"):
        return None, {}
    row = {"bedtime": start.strftime("%H:%M"), "wake_time": end.strftime("%H:%M"),
           "sleep_minutes": num(summary["minutesAsleep"])}
    if "minutesAwake" in summary:
        row["awake_minutes"] = num(summary["minutesAwake"])
    for stage in summary.get("stagesSummary", []):
        if stage["type"] in ("DEEP", "REM"):
            row[stage["type"].lower()+"_minutes"] = num(stage["minutes"])
    return end.date().isoformat(), row


class HealthError(RuntimeError):
    pass


def request(session, path, **kwargs):
    for attempt in range(3):
        try:
            r = session.request("POST" if "json" in kwargs else "GET",
                                BASE + path, timeout=(6, 25), allow_redirects=False, **kwargs)
        except requests.RequestException:
            if attempt == 2:
                raise HealthError("Google Health unreachable") from None
        else:
            if r.status_code == 200:
                return r.json()
            if r.status_code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise HealthError(f"HTTP {r.status_code}")
        time.sleep(2**attempt)


def points(session, slug, first, stop):
    roll = slug in ROLLUP
    method = "dailyRollUp" if roll else "reconcile"
    path = f"dataTypes/{slug}/dataPoints:{method}"
    while first < stop:
        end = min(first + timedelta(days=14), stop)
        query = {"dataSourceFamily": FAMILY}
        if roll:
            query.update(windowSizeDays=1, range={"start": civil(first), "end": civil(end)})
        else:
            key = {"sleep":"sleep.interval.civil_end_time", "exercise":"exercise.interval.civil_start_time"}.get(
                slug, slug.replace("-", "_")+".date")
            query["filter"] = f'{key} >= "{first}" AND {key} < "{end}"'
        seen = set()
        while True:
            resp = request(session, path, **{"json" if roll else "params": dict(query)})
            yield from resp.get("rollupDataPoints" if roll else "dataPoints", [])
            token = resp.get("nextPageToken")
            if not token:
                break
            if token in seen:
                raise HealthError("Repeated page")
            seen.add(token)
            query["pageToken"] = token
        first = end


def collect(session, monday):
    first, stop = monday - timedelta(days=28), monday + timedelta(days=7)
    days, warnings = {}, []
    for slug in [*DAILY, *ROLLUP, "sleep", "exercise"]:
        try:
            rows = {}
            for entry in points(session, slug, first, stop):
                d, values = parse(slug, entry)
                if not values or not first.isoformat() <= d < stop.isoformat():
                    continue
                if slug == "exercise":
                    values["exercise_minutes"] += rows.get(d, {}).get("exercise_minutes", 0)
                if slug == "sleep" and rows.get(d, {}).get("sleep_minutes", 0) > values["sleep_minutes"]:
                    continue
                rows[d] = values
            for d, row in rows.items():
                days.setdefault(d, {}).update(row)
        except HealthError as e:
            if str(e) in ("HTTP 401", "Google Health unreachable"):
                raise
            warnings.append(f"{slug} unavailable ({e})")
        except (ValueError, KeyError, TypeError, OverflowError):
            warnings.append(f"{slug} returned an unexpected measurement")
    if not any(d >= monday.isoformat() for d in days):
        raise HealthError("No current-week readings. Check device sync and Google access. " + " / ".join(warnings))
    return dict(sorted(days.items())), warnings
