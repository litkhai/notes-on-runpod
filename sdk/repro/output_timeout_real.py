#!/usr/bin/env python3
"""Job.output(timeout) against a real queue endpoint (#216, follow-up to #207).

    <venv>/bin/python output_timeout_real.py run --venv 2.4.1=<python> --venv 2.5.0=<python>

`run` creates a temporary CPU endpoint (cpu3c, 2 vCPU, python:3.11-slim, FlashBoot OFF,
workers 0-1), submits one job that sleeps 600 s, and waits until it is IN_PROGRESS.
Then, for each SDK version, it runs this file's `sweep` in that version's Python against
the same running job: Job(endpoint, job_id).output(timeout=T) for each T in --budgets.
Every attempt urllib3 sends (retries included) is logged with its time and read timeout.
Finally it cancels the job and deletes the endpoint, also on failure.

Why sweep T: output() polls /status about every 1 s plus the round trip r. The ~35 s
ConnectionError needs a poll that starts with less than r of the budget left
(sdk/client.md), so the fraction of T values that hit it should be about r / (1 + r).

The API key is read from the repository's .env and never printed.
Results: sdk/results/output_timeout_real.json.
"""
import argparse
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "sdk", "results", "output_timeout_real.json")  # replaced by --out
BUDGETS = [round(3.0 + i * 0.1, 2) for i in range(10)]  # replaced by --budgets
MGMT = "https://api.runpod.io/v2"
JOBS = "https://api.runpod.ai/v2"
UA = "runpod-hols-sdk-216"

HANDLER_SRC = """
import time, runpod
def handler(job):
    s = float(job["input"].get("seconds", 1))
    time.sleep(s)
    return {"slept": s}
runpod.serverless.start({"handler": handler})
"""


def api_key() -> str:
    with open(os.path.join(ROOT, ".env")) as f:
        for line in f:
            if line.startswith("RUNPOD_API_KEY="):
                return line.split("=", 1)[1].strip().strip("'\"")
    sys.exit("RUNPOD_API_KEY not in .env")


def call(method: str, url: str, body=None, timeout=60):
    req = urllib.request.Request(url, method=method, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Authorization": "Bearer " + api_key(), "User-Agent": UA,
                                          "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{method} {url.split('/v2')[1]} -> {e.code} {e.read()[:500]!r}") from None
    return json.loads(raw) if raw else {}


def save(doc: dict) -> None:
    with open(OUT, "w") as f:
        json.dump(doc, f, indent=1)
        f.write("\n")


def sweep(endpoint_id: str, job_id: str, budgets: list) -> dict:
    """Runs inside one SDK version's venv; prints one JSON document."""
    import requests
    import runpod
    import urllib3
    from urllib3.connectionpool import HTTPConnectionPool
    from runpod.endpoint.runner import Job, RunPodClient

    runpod.api_key = api_key()
    attempts = []
    orig = HTTPConnectionPool._make_request

    def logged(self, conn, method, url, *a, **kw):
        t = kw.get("timeout")
        attempts.append({"t": time.monotonic(), "read_timeout": getattr(t, "_read", None)})
        return orig(self, conn, method, url, *a, **kw)

    HTTPConnectionPool._make_request = logged
    client = RunPodClient()

    rtts = []
    for _ in range(10):
        s = time.monotonic()
        client.get(endpoint=f"{endpoint_id}/status/{job_id}", timeout=10)
        rtts.append(round(time.monotonic() - s, 3))
        time.sleep(0.2)

    runs = []
    for budget in budgets:
        attempts.clear()
        job = Job(endpoint_id, job_id, client)
        s = time.monotonic()
        chain = []
        try:
            job.output(timeout=budget)
            chain = ["returned"]
        except Exception as e:  # noqa: BLE001 - the class is the result
            x = e
            while x is not None:
                chain.append(type(x).__name__)
                x = x.__cause__ or x.__context__
        runs.append({"timeout_arg": budget, "elapsed_s": round(time.monotonic() - s, 2), "exception_chain": chain,
                     "attempts": [{"at_s": round(a["t"] - s, 2),
                                   "read_timeout_s": None if a["read_timeout"] is None else round(a["read_timeout"], 3)}
                                  for a in attempts]})
    return {"runpod": runpod.__version__, "requests": requests.__version__, "urllib3": urllib3.__version__,
            "python": sys.version.split()[0], "status_rtt_s": rtts, "runs": runs}


def run(venvs: list, budgets: list) -> None:
    doc = {"date": time.strftime("%Y-%m-%d"), "budgets": budgets, "endpoint": None, "job": None, "versions": {}}
    ep = None
    try:
        ep = call("POST", MGMT + "/serverless", {
            # Unique per run: the second create with the same name got 400 on 2026-12-15 (body not read then).
            "name": "hol-sdk-216-" + time.strftime("%H%M%S"), "type": "QUEUE", "image": "python:3.11-slim",
            "cmd": ["sh", "-c", 'pip install -q runpod==2.4.1 && exec python -c "$HANDLER_SRC"'],
            "env": {"HANDLER_SRC": HANDLER_SRC},
            "cpu": [{"id": "cpu3c", "vcpuCount": 2}], "disk": 5,
            "workers": {"min": 0, "max": 1, "idleTimeout": 5},
            "scaling": {"type": "QUEUE_DELAY", "queueDelay": 4}, "flashboot": "OFF"})
        eid = ep["id"]
        got = call("GET", f"{MGMT}/serverless/{eid}")
        doc["endpoint"] = {"id": eid, "cpu": got.get("cpu"), "flashboot": got.get("flashboot"),
                           "workers": got.get("workers"), "image": got.get("image")}
        save(doc)
        print("endpoint created", eid, "flashboot", got.get("flashboot"), flush=True)

        job = call("POST", f"{JOBS}/{eid}/run", {"input": {"seconds": 600}})
        doc["job"] = {"id": job["id"]}
        save(doc)
        s = time.time()
        status = job.get("status")
        while status != "IN_PROGRESS" and time.time() - s < 600:
            time.sleep(5)
            status = call("GET", f"{JOBS}/{eid}/status/{job['id']}")["status"]
        doc["job"].update(status_before_sweep=status, wait_s=round(time.time() - s, 1))
        save(doc)
        print("job", status, "after", doc["job"]["wait_s"], "s", flush=True)
        if status != "IN_PROGRESS":
            raise SystemExit("job never started; stopping")

        for spec in venvs:
            label, py = spec.split("=", 1)
            p = subprocess.run([py, "-I", os.path.abspath(__file__), "sweep", eid, job["id"], "--budgets", ",".join(map(str, budgets))],
                               capture_output=True, text=True, timeout=1200)
            if p.returncode:
                doc["versions"][label] = {"error": p.stderr[-2000:]}
            else:
                doc["versions"][label] = json.loads(p.stdout)
            save(doc)
            v = doc["versions"][label]
            print(label, "rtt", v.get("status_rtt_s"), flush=True)
            for r in v.get("runs", []):
                print("  T=%.2f  %6.2fs  %s  attempts %d" % (r["timeout_arg"], r["elapsed_s"],
                      "<-".join(r["exception_chain"]), len(r["attempts"])), flush=True)
        doc["job"]["status_after_sweep"] = call("GET", f"{JOBS}/{eid}/status/{job['id']}")["status"]
    finally:
        if ep:
            eid = ep["id"]
            if doc.get("job"):
                try:
                    call("POST", f"{JOBS}/{eid}/cancel/{doc['job']['id']}")
                    doc["job"]["cancelled"] = True
                except Exception as e:  # noqa: BLE001
                    doc["job"]["cancel_error"] = str(e)
            for _ in range(10):
                try:
                    call("DELETE", f"{MGMT}/serverless/{eid}")
                    doc["endpoint"]["deleted"] = True
                    break
                except Exception as e:  # noqa: BLE001 - workers may still be stopping
                    doc["endpoint"]["delete_error"] = str(e)
                    time.sleep(10)
            save(doc)
            print("endpoint deleted" if doc["endpoint"].get("deleted") else "DELETE FAILED " + eid, flush=True)


def main() -> None:
    global OUT
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--venv", action="append", required=True, help="label=path/to/python")
    r.add_argument("--out", default=OUT)
    r.add_argument("--budgets", default=",".join(map(str, BUDGETS)), help="comma-separated timeout values")
    s = sub.add_parser("sweep")
    s.add_argument("endpoint_id")
    s.add_argument("job_id")
    s.add_argument("--budgets", default=",".join(map(str, BUDGETS)))
    a = ap.parse_args()
    budgets = [float(x) for x in a.budgets.split(",")]
    if a.cmd == "run":
        OUT = a.out
        run(a.venv, budgets)
    else:
        print(json.dumps(sweep(a.endpoint_id, a.job_id, budgets)))


if __name__ == "__main__":
    main()
