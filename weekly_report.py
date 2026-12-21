"""Offline Fitbit week in review. All dates in the input are local calendar dates."""

from datetime import timedelta
from math import isfinite
from statistics import mean, median
import re


# Label, unit, decimal places. Durations are stored in minutes.
METRICS = {
    "sleep_minutes": ("Time asleep", "min", 0),
    "steps": ("Steps", "steps", 0),
    "hrv": ("Heart rate variability", "ms", 1),
    "resting_hr": ("Resting heart rate", "bpm", 1),
    "exercise_minutes": ("Exercise", "min", 0),
    "active_minutes": ("Active minutes", "min", 0),
    "calories": ("Energy burned", "kcal", 0),
    "deep_minutes": ("Deep sleep", "min", 0),
    "rem_minutes": ("REM sleep", "min", 0),
    "awake_minutes": ("Awake during sleep", "min", 0),
    "spo2": ("Blood oxygen", "%", 1),
    "breathing_rate": ("Breathing rate", "breaths/min", 1),
}
CLOCKS = {"bedtime": "Bedtime", "wake_time": "Wake time"}
CORE = ("sleep_minutes", "steps", "hrv", "resting_hr")
COLORS = ("#6555bc", "#087970", "#2064ae", "#ae502c")
WEEK = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
DASH = "—"


def _clean(key, value):
    if key in CLOCKS:
        return value if re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", str(value)) else None
    if isinstance(value, bool):
        return None
    try:
        x = float(value)
    except (ValueError, TypeError, OverflowError):
        return None
    if not isfinite(x) or x < 0 or (key == "spo2" and x > 100):
        return None
    if x == 0 and key in ("resting_hr", "spo2", "breathing_rate", "sleep_minutes"):
        return None
    return x


def _duration(minutes):
    h, m = divmod(round(minutes), 60)
    return f"{h}h {m:02d}m" if h else f"{m} min"


def _format(key, value, compact=False):
    if value is None:
        return DASH
    if key in CLOCKS:
        return value
    _, unit, places = METRICS[key]
    if unit == "min" and not compact:
        return _duration(value)
    if compact and key == "sleep_minutes":
        h, m = divmod(round(value), 60)
        return f"{h}h{m:02d}"
    result = f"{value:,.{places}f}"
    if compact or key == "steps":
        return result
    return result + ("" if unit == "%" else " ") + unit


def _observed(values):
    return [v for v in values if v is not None]


def _avg(values, minimum=1):
    values = _observed(values)
    return mean(values) if len(values) >= minimum else None


def _delta(key, current, previous):
    if previous is None or current is None:
        return DASH
    _, unit, places = METRICS[key]
    d = round(current - previous, places)
    if not d:
        return "No change"
    unit = "pp" if unit == "%" else unit
    sign = "+" if d > 0 else "−"
    return f"{sign}{abs(d):,.{places}f} {unit}"


def _collect(days, week_start):
    if week_start.weekday() != 0:
        raise ValueError("week_start must be a Monday")
    dates = [week_start + timedelta(days=i) for i in range(-28, 7)]
    rows = [days.get(d.isoformat()) or {} for d in dates]
    return {k: [_clean(k, row.get(k)) for row in rows] for k in (*METRICS, *CLOCKS)}


def _clock_span(values):
    # The smallest arc containing all bedtimes handles nights on both sides of midnight.
    times = sorted(int(v[:2]) * 60 + int(v[3:]) for v in values)
    gaps = [b - a for a, b in zip(times, times[1:] + [times[0] + 1440])]
    return 1440 - max(gaps)


def _insights(data):
    current = {k: values[-7:] for k, values in data.items()}
    insights = []
    sleep = _observed(current["sleep_minutes"])
    if sleep:
        text = f"You averaged {_duration(mean(sleep))} of sleep across {len(sleep)} recorded " + (
            "night." if len(sleep) == 1 else "nights.")
        before = _avg(data["sleep_minutes"][-14:-7], 4)
        if len(sleep) >= 4 and before is not None:
            diff = round(mean(sleep) - before)
            if diff:
                direction = "more" if diff > 0 else "less"
                text += f" That’s {_duration(abs(diff))} {direction} per night than last week."
            else:
                text += " That matches last week’s average to the nearest minute."
        if len(sleep) >= 3 and round(max(sleep) - min(sleep)) > 0:
            night = WEEK[current["sleep_minutes"].index(min(sleep))]
            text += f" The shortest sleep was recorded on {night} ({_duration(min(sleep))})."
        bedtimes = _observed(current["bedtime"])
        if len(bedtimes) >= 4:
            span = _clock_span(bedtimes)
            text += f" Bedtimes spanned {_duration(span)}." if span else " Every recorded bedtime was the same."
        insights.append(("Sleep", text))
    steps = _observed(current["steps"])
    exercise = _observed(current["exercise_minutes"])
    activity = []
    if steps:
        n = len(steps)
        unit = "day" if n == 1 else "days"
        activity.append(f"Your Fitbit recorded {sum(steps):,.0f} steps across {n} {unit}.")
        if len(steps) >= 3 and max(steps) != min(steps):
            day = WEEK[current["steps"].index(max(steps))]
            activity.append(f"{day} had the most steps ({max(steps):,.0f}).")
        week, weekend = _avg(current["steps"][:5], 4), _avg(current["steps"][5:], 2)
        if week is not None and weekend is not None and round(abs(week - weekend)) > 0:
            more = "more" if weekend > week else "fewer"
            activity.append(f"You averaged {abs(weekend - week):,.0f} {more} steps per day on the weekend than on weekdays.")
    if exercise:
        count = sum(x > 0 for x in exercise)
        unit = "day" if count == 1 else "days"
        if count:
            activity.append(f"Logged exercise added up to {_duration(sum(exercise))} across {count} {unit}.")
        else:
            activity.append("The available records show zero exercise minutes.")
    if activity:
        insights.append(("Movement", " ".join(activity)))
    heart = []
    for key, name in (("hrv", "HRV"), ("resting_hr", "Resting heart rate")):
        values = _observed(current[key])
        if not values:
            continue
        baseline = _avg(data[key][:-7], 14)
        text = f"{name} averaged {_format(key, mean(values))}"
        if len(values) >= 4 and baseline is not None:
            d = round(mean(values) - baseline, 1)
            if d:
                direction = "above" if d > 0 else "below"
                text += f", {_format(key, abs(d))} {direction} your four-week average"
            else:
                text += ", in line with your four-week average"
        elif len(values) > 1:
            text += f", ranging from {_format(key, min(values))} to {_format(key, max(values))}"
        heart.append(text + ".")
    if heart:
        insights.append(("Heart", " ".join(heart)))
    if not insights:
        if any(_observed(v) for v in current.values()):
            insights.append(("Coverage", "Only a few metrics are available this week. See the daily readings below."))
        else:
            insights.append(("No readings", "No Fitbit measurements are available for this week. Check your last device sync and Google Health permissions."))
    return insights


def _paired(data):
    """Describe paired observations only. Avoid ranking coincidental correlations."""
    pairs = [(minutes, hrv) for minutes, hrv in zip(data["sleep_minutes"], data["hrv"])
             if minutes is not None and hrv is not None]
    if len(pairs) < 14:
        return None
    threshold = median(m for m, _ in pairs)
    shorter = [v for m, v in pairs if m < threshold]
    longer = [v for m, v in pairs if m >= threshold]
    if min(len(shorter), len(longer)) < 6:
        return None
    return (f"Over the five weeks ending Sunday, {len(pairs)} dates had both sleep and HRV readings. "
            f"On {len(shorter)} nights below your median sleep duration of about {_duration(threshold)}, "
            f"HRV averaged {mean(shorter):.1f} ms. On the other {len(longer)} nights, it averaged "
            f"{mean(longer):.1f} ms. This comparison alone can’t tell us whether sleep duration affected HRV.")


def _range(start):
    end = start + timedelta(days=6)
    first = start.strftime("%d %b %Y" if start.year != end.year else "%d %b")
    return f"{first} – {end:%d %b %Y}"


def summarize(days, week_start):
    """Text-only digest for a private notification or local conversation."""
    data = _collect(days, week_start)
    sentences = [f"Fitbit · {_range(week_start)}"] + [s for _, s in _insights(data)]
    paired = _paired(data)
    if paired and _observed(data["hrv"][-7:]) and _observed(data["sleep_minutes"][-7:]):
        sentences.append(paired)
    return "\n\n".join(sentences)


def _chart(key, values, baseline, color):
    """Seven aligned points, gaps for missing dates and zero-based bars."""
    label = METRICS[key][0]
    bars = key == "steps" or key.endswith("_minutes")
    points = _observed(values) + ([] if baseline is None else [baseline])
    pad = max(1, (max(points) - min(points)) * .2)
    lo = 0 if bars else max(0, min(points) - pad)
    hi = max(1, max(points)) if bars else max(points) + pad

    def y(v):
        return 116 - 88 * (v - lo) / (hi - lo)

    labels = [f"{d} {_format(key, v)}" for d, v in zip(WEEK, values)]
    svg = [f'<svg viewBox="0 0 448 148" role="img" aria-label="{label}. {", ".join(labels)}">',
           '<path d="M1 116H447 M1 72H447 M1 28H447" stroke="#e5e9ec" fill="none"/>']
    tops = []
    for i, v in enumerate(values):
        x = 32 + 64 * i
        tops.append(f'<text x="{x}" y="139">{WEEK[i][:3]}</text>')
        if v is None:
            tops.append(f'<text x="{x}" y="74">—</text>')
            continue
        cy = y(v)
        tops.append(f'<text x="{x}" y="{cy-10:.1f}" class="number">{_format(key, v, True)}</text>')
        if bars:
            height = 116 - cy
            svg.append(f'<rect x="{x-17}" y="{cy:.1f}" width="34" height="{height:.1f}" rx="4" fill="{color}"/>')
        else:
            if i and values[i - 1] is not None:
                svg.append(f'<path d="M{x-64} {y(values[i-1]):.1f}L{x} {cy:.1f}" stroke="{color}" stroke-width="2.5"/>')
            tops.append(f'<circle cx="{x}" cy="{cy:.1f}" r="5" stroke="white" stroke-width="2" fill="{color}"/>')
    if baseline is not None:
        path = f"M1 {y(baseline):.1f}H447"
        svg.append(f'<path d="{path}" stroke="white" stroke-width="4" opacity=".8"/>'
                   f'<path d="{path}" stroke="#516375" stroke-width="1.5" stroke-dasharray="4 5"/>')
    return "".join(svg + tops) + "</svg>"


def _card(key, values, color):
    series = values[-7:]
    count = len(_observed(series))
    current = _avg(series)
    baseline = _avg(values[:-7], 14)
    previous = _avg(values[-14:-7], 4)
    if count >= 4 and previous is not None:
        delta = _delta(key, current, previous)
        change = f"{delta} vs last week" if delta != "No change" else "Same as last week"
    else:
        change = "Limited weekly comparison"
    ref = f'<span class="line"></span> Prior 28 days · {_format(key, baseline)}' if baseline is not None else "Building your 28-day average"
    return f"""<article>
    <div class="row"><h3>{METRICS[key][0]}</h3><span>{count} / 7 days</span></div>
    <div class="row"><strong style="color:{color}">{_format(key, current)}</strong><small>{change}</small></div>
    {_chart(key, series, baseline, color)}
    <div class="ref">{ref}</div></article>"""


def _tables(data, dates):
    comparisons, daily = [], []
    for key, values in data.items():
        current = values[-7:]
        if not _observed(current):
            continue
        label = CLOCKS[key] if key in CLOCKS else METRICS[key][0]
        daily.append(f'<tr><th scope="row">{label}</th>' +
                     "".join(f"<td>{_format(key, v)}</td>" for v in current) + "</tr>")
        if key in CLOCKS:
            continue
        row = [f'<th scope="row">{label}</th>']
        for period in (current, values[-14:-7], values[:-7]):
            row.append(f'<td>{_format(key, _avg(period))} <small>{len(_observed(period))}/{len(period)}</small></td>')
        for period, minimum in ((values[-14:-7], 4), (values[:-7], 14)):
            row.append(f'<td>{_delta(key, _avg(current, 4), _avg(period, minimum))}</td>')
        comparisons.append("<tr>" + "".join(row) + "</tr>")

    def table(headers, rows, caption):
        return (f'<div class="scroll" tabindex="0"><table aria-label="{caption}"><thead><tr>'
                + "".join(f'<th scope="col">{label}</th>' for label in headers)
                + "</tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>")

    result = ""
    if comparisons:
        result += '<h2>Averages and changes</h2><p class="note">Each fraction shows how many days supplied a reading.</p>'
        result += table(["Measure", "This week", "Last week", "Prior 28 days", "vs last week", "vs 28 days"],
                        comparisons, "Averages and changes")
    if daily:
        result += '<h2>Daily readings</h2>'
        result += table(["Measure"] + [f"{WEEK[i][:3]} {d.day}" for i, d in enumerate(dates)], daily, "Daily readings")
    return result


_STYLE = """
*{box-sizing:border-box}
body{margin:0;color:#172f42;background:#f3f5f6;font:16px/1.53 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;font-variant-numeric:tabular-nums}
main{max-width:1130px;margin:auto;padding:28px 30px 60px}
header{background:#102e41;color:#fff;padding:27px 35px 36px;border-radius:20px}
.row{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
.brand{font-size:13px;font-weight:650;letter-spacing:1.55px;text-transform:uppercase;color:#a6e8d2}
header .row:first-child{padding-bottom:23px;border-bottom:1px solid #ffffff36}
.brand svg{height:20px;vertical-align:middle;margin-right:10px;width:32px}
h1,h2,h3,p{margin:0}
h1{font:normal clamp(38px,5vw,63px)/1.08 Georgia,serif;letter-spacing:-.04em}
header .row:last-child{padding-top:25px;align-items:end}
.date{font-size:19px;color:#e0efef;padding-bottom:4px}
.demo{background:#fff1b7;color:#583814;text-align:center;padding:10px;font-weight:700;margin-bottom:12px;border-radius:8px}
.brief{padding:9px 10px 0}
.brief section{display:grid;grid-template-columns:145px 1fr;padding:16px 0;gap:16px;border-bottom:1px solid #d5dfe6}
.brief section:last-child{border:0}
.brief h3{color:#106e68}
h2{font-size:24px;letter-spacing:-.03em;line-height:1.2;margin:32px 0 12px}
h3{font-size:16px}
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:15px}
article,.scroll{background:white;border:1px solid #dbe3e7;border-radius:16px}
article{padding:19px 22px 15px}
article .row{color:#5d7081;font-size:13px}
article .row:nth-child(2){margin:4px 0 10px}
article h3{color:#162e42}
strong{font-size:30px;font-weight:650;letter-spacing:-.03em}
small,.ref{font-size:13px;color:#536879}
article svg{width:100%;display:block}
text{font-size:13px;text-anchor:middle;fill:#536879}
.number{font-size:13px;font-weight:600;fill:#183043;paint-order:stroke;stroke:white;stroke-width:4;stroke-linejoin:round}
.line{display:inline-block;width:25px;border-top:2px dashed #516375;vertical-align:middle;margin-right:6px}
.ref{padding-top:12px;margin-top:8px;border-top:1px solid #e6eaed}
.note,footer{font-size:14px;color:#526777}
.note{margin:0 0 13px}
aside{background:#e5efee;margin:18px 0;padding:19px 23px;border-radius:12px}
aside h3{color:#11665f;margin-bottom:5px}
.scroll{overflow:auto}
table{width:100%;white-space:nowrap;border-collapse:separate;border-spacing:0;font-size:14px}
th,td{text-align:right;border-bottom:1px solid #e4e9ec;padding:11px 15px}
th:first-child{text-align:left;position:sticky;left:0;background:#fff}
th{font-weight:600}
thead th,thead th:first-child{background:#e9eef2;color:#435a6b;font-size:13px}
tbody tr:last-child>*{border-bottom:none}
tbody tr:hover>*{background:#f2f9f8}
td small{font-size:11px;margin-left:4px;color:#607483}
footer{padding:22px 0 0}
footer p{margin:7px 0}
@media(max-width:820px){
 main{padding:16px 12px 40px}
 .grid{grid-template-columns:minmax(0,1fr)}
 .brief section{display:block}
 .brief h3{margin:0 0 5px}
 header{padding:20px}
 article{padding:15px}
 article .row:nth-child(2){gap:0 10px}
 th,td{padding:10px}
 .brand{font-size:11px}
}
@media print{
 @page{size:A4 landscape;margin:12mm}
 body{background:white;font-size:13px;print-color-adjust:exact;-webkit-print-color-adjust:exact}
 main{padding:0;max-width:none}
 h1{font-size:38px}
 h2{break-after:avoid;margin:18px 0 10px}
 .grid{grid-template-columns:repeat(2,minmax(0,1fr))}
 article,section,aside,tr,header{break-inside:avoid}
 article{padding:12px}
 .scroll{overflow:visible}
 table,thead th,thead th:first-child{font-size:11px}
 th:first-child{position:static}
 th,td{padding:7px 8px}
 header{padding:20px}
}
"""


def render_report(days, week_start, *, demo=False):
    """Render a full static HTML document, without external assets or scripts."""
    data = _collect(days, week_start)
    dates = [week_start + timedelta(days=i) for i in range(7)]
    date_range = _range(week_start)
    coverage = sum(any(values[i] is not None for values in data.values()) for i in range(-7, 0))
    missing = [METRICS[key][0].lower() for key in CORE if not _observed(data[key][-7:])]
    insights = "".join(f"<section><h3>{title}</h3><p>{text}</p></section>" for title, text in _insights(data))
    badge = '<div class="demo">Sample report · All readings are simulated</div>' if demo else ""
    contents = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>{'Sample · ' if demo else ''}Fitbit weekly report · {date_range}</title>
<style>{_STYLE}</style></head>
<body><main>{badge}
<header>
<div class="row"><span class="brand"><svg viewBox="0 0 32 20" aria-hidden="true"><path d="M1 11h6l4-8 6 14 5-10 3 4h6" fill="none" stroke="#a6e8d2" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/></svg>PatrykOS &nbsp; / &nbsp; Fitbit</span>
<span>{coverage} of 7 days with readings</span></div>
<div class="row"><h1>Your week in review</h1><span class="date">{date_range}</span></div>
</header><div class="brief">{insights}</div>"""

    if missing and coverage:
        contents += '<p class="note">No readings this week for ' + ", ".join(missing) + ".</p>"
    keys = [k for k in METRICS if _observed(data[k][-7:])][:4]
    if keys:
        cards = "".join(_card(k, data[k], COLORS[i]) for i, k in enumerate(keys))
        contents += f'<h2>Daily patterns</h2><p class="note">The large numbers show your averages for the week.</p><div class="grid">{cards}</div>'
    paired = _paired(data)
    if paired and _observed(data["hrv"][-7:]) and _observed(data["sleep_minutes"][-7:]):
        contents += f"<aside><h3>Sleep and HRV over five weeks</h3><p>{paired}</p></aside>"
    contents += _tables(data, dates)
    if keys:
        contents += f"""<footer><p>The prior 28 days ran from {week_start-timedelta(days=28):%d %b %Y} to {week_start-timedelta(days=1):%d %b %Y}.
        Comparisons require at least four readings in each weekly period and 14 for the four-week baseline.
        Changes use unrounded averages. A dash marks missing data or insufficient coverage.</p>
        <p>Each average uses only available readings. A day with a reading may include partial wear time.
        Sleep is dated by the morning you woke up. Active minutes combine moderate and vigorous activity.
        Exercise minutes reflect recorded active time per day with a duration. These can overlap with active minutes.
        Fitbit measurements are estimates. Changes in blood oxygen are shown in percentage points (pp).</p></footer>"""
    return contents + "</main></body></html>"
