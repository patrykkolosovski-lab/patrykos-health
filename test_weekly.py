"""Offline checks with fabricated data. Does not use Google credentials."""
from datetime import datetime, date, timedelta
from pathlib import Path
import tempfile
import json
import unittest
from unittest.mock import patch, Mock

import fitbit
import weekly
from weekly_report import render_report

MON = date(2026, 12, 14)
START = fitbit.civil(MON)
INTERVAL = dict(startTime="2026-12-13T23:30:00Z", endTime="2026-12-14T07:30:00Z",
                startUtcOffset="3600s", endUtcOffset="3600s")
MAIN = {"sleep":{"metadata":{"mainSleep":True}, "interval":INTERVAL,
                 "summary":{"minutesAsleep":"442","minutesAwake":"38",
                            "stagesSummary":[{"type":"REM","minutes":"84"}]}}}


def fixture():
    # Entirely synthetic. No external files or real observations.
    import random
    r = random.Random(37)
    result = {}
    for i in range(-28, 7):
        d = MON + timedelta(days=i)
        minutes = r.randint(370, 520) + (15 if i >= 0 else 0)
        awake = r.randint(20, 50)
        start = datetime.combine(d, datetime.min.time()) + timedelta(minutes=r.randint(-45,65))
        row = dict(sleep_minutes=minutes, deep_minutes=r.randint(55, 96), rem_minutes=r.randint(67,110),
                   awake_minutes=awake, bedtime=start.strftime("%H:%M"),
                   wake_time=(start+timedelta(minutes=minutes+awake)).strftime("%H:%M"),
                   steps=r.randint(4200, 15900), active_minutes=r.randint(12,65),
                   resting_hr=r.randint(52,60), hrv=round(58+(minutes-440)*0.07+r.uniform(-4,4),1),
                   calories=r.randint(2250, 2850), breathing_rate=round(r.uniform(13,16),1),
                   spo2=round(r.uniform(95,99),1))
        if i%2 == 0:
            row["exercise_minutes"] = r.randint(43, 74)
        if i == 2:
            del row["hrv"]
        result[str(d)] = row
    return result


class Tests(unittest.TestCase):
    def test_calendar(self):
        for i in range(7):
            self.assertEqual(fitbit.last_monday(MON+timedelta(days=7+i)), MON)
        self.assertEqual(fitbit.last_monday(date(2027,1,1)), date(2026,12,21))

    def test_sleep(self):
        d, row = fitbit.parse("sleep", MAIN)
        self.assertEqual(d, str(MON))
        self.assertEqual(row, dict(sleep_minutes=442, awake_minutes=38, rem_minutes=84,
                                   bedtime="00:30",wake_time="08:30"))
        self.assertFalse(fitbit.parse("sleep", {"sleep":{"metadata":{"mainSleep":False},
                                                        "interval":INTERVAL}})[1])

    def test_rollup(self):
        entry = dict(civilStartTime=START)
        self.assertEqual(fitbit.parse("steps",entry)[1],{})
        self.assertEqual(fitbit.parse("steps",dict(entry, steps={"countSum":"0"}))[1],{"steps":0})
        levels = [{"activityLevel":k,"activeMinutesSum":v} for k,v in zip(
            ("LIGHT","MODERATE","VIGOROUS"), ("112","12","7"))]
        self.assertEqual(fitbit.parse("active-minutes",dict(entry, activeMinutes={
            "activeMinutesRollupByActivityLevel":levels}))[1],{"active_minutes":19})

    def test_collect(self):
        def fake(session,slug,*args):
            if slug == "daily-heart-rate-variability":
                return [{"dailyHeartRateVariability":dict(START, averageHeartRateVariabilityMilliseconds=61.1)}]
            if slug == "exercise":
                return [{"exercise":{"interval":INTERVAL,"activeDuration":"900s"}}]*2
            if slug == "steps":
                raise fitbit.HealthError("HTTP 403")
            return [MAIN] if slug == "sleep" else []
        with patch("fitbit.points", fake):
            days, warnings = fitbit.collect(None,MON)
            self.assertEqual(days[str(MON)]["hrv"],61.1)
            self.assertEqual(days[str(MON)]["exercise_minutes"],30)
            self.assertEqual(len(warnings),1)

    def test_pages(self):
        session=Mock()
        session.request.side_effect = [Mock(status_code=200,json=Mock(return_value=resp))
              for resp in ({"nextPageToken":"a","dataPoints":[MAIN]}, {"dataPoints":[MAIN]}, {}, {})]
        self.assertEqual(list(fitbit.points(session, "sleep", MON-timedelta(days=28),MON+timedelta(days=7))),[MAIN]*2)
        calls = session.request.call_args_list
        self.assertEqual(calls[1].kwargs["params"]["pageToken"],"a")
        self.assertIn('sleep.interval.civil_end_time < "2026-12-21"',calls[-1].kwargs["params"]["filter"])
        self.assertTrue(all(c.kwargs["params"]["dataSourceFamily"]==fitbit.FAMILY for c in calls))

    def test_empty(self):
        with patch("fitbit.points",return_value=[]):
            with self.assertRaises(fitbit.HealthError):
                fitbit.collect(None,MON)

    def test_report_and_freshness(self):
        now=datetime(2026,12,21,9,tzinfo=fitbit.ZONE)
        with tempfile.TemporaryDirectory() as tmp, patch.object(weekly,"HOME",Path(tmp)), patch.object(
                weekly, "collect", return_value=(fixture(),[])):
            self.assertTrue(weekly.due(now))
            dest=weekly.save_report(None, MON)
            self.assertFalse(weekly.due(now))
            self.assertTrue(weekly.due(now+timedelta(days=7)))
            self.assertEqual(dest.stat().st_mode & 0o777, 0o600)
            self.assertEqual(dest.read_text().count('<svg'),5)
            self.assertEqual(json.loads((Path(tmp)/"latest.json").read_text())["week_start"],str(MON))
            self.assertIn("simulated",render_report(fixture(),MON,demo=True))


if __name__ == "__main__":
    unittest.main()
