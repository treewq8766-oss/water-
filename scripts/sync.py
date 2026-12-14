import io, json, os, subprocess, zipfile, datetime as dt
from pathlib import Path

try:
    import fitdecode
except ImportError:
    fitdecode = None

OUT = Path("data/data.json")
today = dt.date.today()
old = json.loads(OUT.read_text()) if OUT.exists() else {"days": {}, "activities": []}
bf = os.environ.get("BACKFILL_DAYS", "").strip()
back = int(bf) if bf else (10 if OUT.exists() else 90)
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
astart = start if bf else (today - dt.timedelta(days=90) if any("ev" not in a for a in old["activities"]) else start)
RACE_IDS = set()
for fn in ("data/race_ids.json", "data/races.json"):
    fp = Path(fn)
    if fp.exists():
        try:
            RACE_IDS |= {int(i) for i in json.loads(fp.read_text())}
        except Exception as e:
            print("WARN", fn, e)
for page in range(40):
    r = gc("activities", "--start", str(page * 50), "--limit", "50", "--start-date", str(astart))
    if not r:
        break
    for a in r:
        acts[a["activityId"]] = {"sp": acts.get(a["activityId"], {}).get("sp"),
            "id": a["activityId"], "date": a.get("startTimeLocal"),
            "type": g(a, "activityType", "typeKey"),
            "km": round((a.get("distance") or 0) / 1000, 2),
            "min": round((a.get("duration") or 0) / 60, 1),
            "hr": a.get("averageHR"), "maxHr": a.get("maxHR"), "speed": a.get("averageSpeed"),
            "elev": a.get("elevationGain"), "load": a.get("activityTrainingLoad"),
            "ev": g(a, "eventType", "typeKey"), "race": g(a, "eventType", "typeKey") == "race" or a["activityId"] in RACE_IDS,
            "te": a.get("aerobicTrainingEffect"), "cad": a.get("averageRunningCadenceInStepsPerMinute"),
            "z": [round((a.get(f"hrTimeInZone_{i}") or 0) / 60, 1) for i in range(1, 6)],
        }
    if len(r) < 50:
        break


def alt(r):
    v = r.get("enhanced_altitude")
    return v if v is not None else r.get("altitude")


def mean(x):
    x = [i for i in x if i]
    return round(sum(x) / len(x), 1) if x else None


def km_splits(blob):
    recs = []
    with fitdecode.FitReader(io.BytesIO(blob)) as fr:
        for f in fr:
            if isinstance(f, fitdecode.FitDataMessage) and f.name == "record":
                d = {k: (f.get_value(k) if f.has_field(k) else None) for k in
                     ("timestamp", "distance", "heart_rate", "enhanced_altitude", "altitude", "cadence")}
                if d["timestamp"] and d["distance"] is not None:
                    recs.append(d)
    out, nxt, prev, st = [], 1000, None, None
    sec = up = down = el = 0
    hr, cad = [], []

    def close(r):
        dist = r["distance"] - st["distance"]
        if dist < 100:
            return
        a1, a0 = alt(r), alt(st)
        c = mean(cad)
        out.append({"d": round(dist), "s": round(sec), "p": max(round(el - sec), 0), "hr": mean(hr), "up": round(up), "down": round(down),
                    "g": round((a1 - a0) / dist * 100, 1) if a1 is not None and a0 is not None else None,
                    "alt": round(a1) if a1 is not None else None, "cad": round(c * 2) if c else None})

    for r in recs:
        if st is None:
            st = r
        if prev:
            gap = (r["timestamp"] - prev["timestamp"]).total_seconds()
            if 0 < gap <= 600:
                el += gap
            if 0 < gap <= 15:
                sec += gap
            a1, a0 = alt(r), alt(prev)
            if a1 is not None and a0 is not None:
                up += max(a1 - a0, 0)
                down += max(a0 - a1, 0)
        hr.append(r["heart_rate"])
        cad.append(r["cadence"])
        prev = r
        if r["distance"] >= nxt:
            close(r)
            st = r
            sec = up = down = el = 0
            hr, cad = [], []
            nxt += 1000
    if prev and st and prev["distance"] > st["distance"]:
        close(prev)
    return out


def get_fit(aid):
    p = Path(f"/tmp/{aid}.zip")
    r = subprocess.run(["gc-personal", "--quiet", "activity-download", str(aid), "-o", str(p)],
                       capture_output=True, text=True)
    if r.returncode or not p.exists():
        print("WARN download", aid, r.stderr.strip()[-100:])
        return None
    with zipfile.ZipFile(p) as z:
        n = [x for x in z.namelist() if x.lower().endswith(".fit")]
        return z.read(n[0]) if n else None


if fitdecode:
    todo = [a for a in sorted(acts.values(), key=lambda a: (bool(a.get("race")), a["date"] or ""), reverse=True)
            if "running" in (a["type"] or "") and (a.get("sp") is None or (a["sp"] and "p" not in a["sp"][0]))]
    for a in todo[:30]:
        blob = get_fit(a["id"])
        if blob is None:
            continue
        try:
            a["sp"] = km_splits(blob)
        except Exception as e:
            print("WARN fit", a["id"], e)
            a["sp"] = []

OUT.parent.mkdir(exist_ok=True)
hz = gc("heart-rate-zones") or []
hz = next((z for z in hz if "run" in (z.get("sport") or "").lower()), hz[0] if hz else {})
hrz = [hz.get(f"zone{i}Floor") for i in range(1, 6)] if hz else old.get("hrz")
out = {"hrz": hrz, "updated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"),
       "days": dict(sorted(D.items())),
       "activities": sorted(acts.values(), key=lambda a: a["date"] or "")}
OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
print("days:", len(D), "activities:", len(acts))
