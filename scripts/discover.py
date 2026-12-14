import json
import subprocess
import datetime as dt


def run(args):
    r = subprocess.run(["gc-personal", *args], capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


def shape(x, path="", depth=0):
    if depth > 4:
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
yesterday = today - dt.timedelta(days=1)
start = today - dt.timedelta(days=30)

print("===== gc-personal --help =====")
print(run(["--help"])[1])

jobs = {
    "activities": ["activities", "--start", "0", "--limit", "5",
                   "--start-date", str(start)],
    "sleep": ["sleep", "--date", str(yesterday)],
    "steps": ["steps", "--start-date", str(start), "--end-date", str(today)],
}

for name, args in jobs.items():
    print(f"\n===== {name} =====")
    code, out, err = run(args)
    if code != 0:
        print("ERROR:", err[:300])
        continue
    try:
        shape(json.loads(out))
    except Exception:
        print(f"Output is not JSON (length {len(out)})")
