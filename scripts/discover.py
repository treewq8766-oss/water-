import json
import subprocess
import datetime as dt


def run(args):
    r = subprocess.run(["gc-personal", "--quiet", *args],
                       capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


def shape(x, path="", depth=0):
    if depth > 3:
        return
    if isinstance(x, dict):
        for k, v in x.items():
            p = f"{path}.{k}" if path else k
            print(f"{p}: {type(v).__name__}")
            if isinstance(v, (dict, list)):
                shape(v, p, depth + 1)
    elif isinstance(x, list):
        print(f"{path}: {len(x)} items")
        if x:
            shape(x[0], path + "[0]", depth + 1)


today = dt.date.today()
d1 = str(today - dt.timedelta(days=1))
s7 = str(today - dt.timedelta(days=7))
t = str(today)

commands = [
    "steps", "daily-summaries", "hrv-summaries", "hrv", "body-battery",
    "stress", "heart-rate", "vo2-max", "sleep-summaries",
    "heart-rate-zones", "spo2", "fitness-age",
]

variants = [
    ["--start-date", s7, "--end-date", t],
    ["--date", d1],
    ["--start", s7, "--end", t],
    [],
]

for cmd in commands:
    print(f"\n########## {cmd} ##########")
    _, helptext, _ = run([cmd, "--help"])
    print(helptext[:700])
    ok = False
    errors = []
    for v in variants:
        code, out, err = run([cmd, *v])
        if code == 0:
            try:
                data = json.loads(out)
            except Exception:
                errors.append(f"{v}: not JSON")
                continue
            print(f">>> WORKED WITH: {' '.join(v) or '(no args)'}")
            shape(data)
            ok = True
            break
        errors.append(f"{' '.join(v)}: {err.strip()[-120:]}")
    if not ok:
        print(">>> ALL FAILED")
        for e in errors:
            print("   ", e)
