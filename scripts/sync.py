import json, os, subprocess, datetime as dt
from pathlib import Path

OUT = Path("data/data.json")
today = dt.date.today()
old = json.loads(OUT.read_text()) if OUT.exists() else {"days": {}, "activities": []}
back = 10 if OUT.exists() else int(os.environ.get("BACKFILL_DAYS", "90"))
start = today - dt.timedelta(days=back)
D = old["days"]


def gc(*a):
    r = subprocess.run(["gc-personal", "--quiet", *a], capture_output=True, text=True)
    if r.returncode:
        print("WARN", a[0], r.stderr.strip()[-150:])
        return None
    try:
        return json.loads(r.stdout)
    except Exception:
        return None


def g(d, *ks):
    for k in ks:
        d = d.get(k) if isinstance(d, dict) else None
    return d


def put(date, **kw):
    if date:
        D.setdefault(date, {}).update({k: v for k, v in kw.items() if v is not None})


def chunks(s, e, n=6):
    while s <= e:
        t = min(s + dt.timedelta(days=n), e)
        yield str(s), str(t)
        s = t + dt.timedelta(days=1)


for s, e in chunks(start, today):
    rng = ["--start-date", s, "--end-date", e]
    for x in gc("steps", *rng) or []:
        put(x.get("calendarDate"), steps=x.get("totalSteps"))
    for x in (gc("daily-summaries", *rng) or {}).get("data", []):
        put(x.get("calendarDate"), rhr=g(x, "heartRate", "restingValue"),
            bbMax=g(x, "bodyBattery", "maxValue"), bbMin=g(x, "bodyBattery", "minValue"),
            stress=g(x, "stress", "avgLevel"))
    for x in gc("sleep-summaries", *rng) or []:
        put(x.get("calendarDate"), score=g(x, "sleepScores", "overall", "value"),
            sleep=x.get("sleepTimeSeconds"), deep=x.get("deepSleepSeconds"),
            light=x.get("lightSleepSeconds"), rem=x.get("remSleepSeconds"),
            awake=x.get("awakeSleepSeconds"))
    for x in (gc("hrv-summaries", *rng) or {}).get("hrvSummaries", []):
        put(x.get("calendarDate"), hrv=x.get("lastNightAvg"), hrvWeekly=x.get("weeklyAvg"),
            hrvLow=g(x, "baseline", "balancedLow"), hrvHigh=g(x, "baseline", "balancedUpper"))
    for x in gc("vo2-max", *rng) or []:
        v = x.get("generic") or {}
        put(v.get("calendarDate"), vo2=v.get("vo2MaxValue"))

acts = {a["id"]: a for a in old["activities"]}
for page in range(10):
    r = gc("activities", "--start", str(page * 50), "--limit", "50", "--start-date", str(start))
    if not r:
        break
    for a in r:
        acts[a["activityId"]] = {
            "id": a["activityId"], "date": a.get("startTimeLocal"),
            "type": g(a, "activityType", "typeKey"),
            "km": round((a.get("distance") or 0) / 1000, 2),
            "min": round((a.get("duration") or 0) / 60, 1),
            "hr": a.get("averageHR"), "maxHr": a.get("maxHR"), "speed": a.get("averageSpeed"),
            "elev": a.get("elevationGain"), "load": a.get("activityTrainingLoad"),
            "te": a.get("aerobicTrainingEffect"), "cad": a.get("averageRunningCadenceInStepsPerMinute"),
            "z": [round((a.get(f"hrTimeInZone_{i}") or 0) / 60, 1) for i in range(1, 6)],
        }
    if len(r) < 50:
        break

OUT.parent.mkdir(exist_ok=True)
out = {"updated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"),
       "days": dict(sorted(D.items())),
       "activities": sorted(acts.values(), key=lambda a: a["date"] or "")}
OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
print("days:", len(D), "activities:", len(acts))
