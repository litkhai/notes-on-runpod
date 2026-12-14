"""Reproduce #207: Job.output(timeout=4) raising ConnectionError after ~34 s.

No Runpod account, no API key, no network beyond 127.0.0.1. A local server
answers every GET /{endpoint}/status/{job} with IN_PROGRESS after `latency`
seconds; the SDK's Job is pointed at it and asked for output(timeout=4).

The SDK code under test comes from one of:
  --src DIR   a runpod-python source tree (DIR/runpod/endpoint/runner.py and
              helpers.py are copied into a stub package, so the rest of the
              SDK and its dependencies are not needed)
  (default)   the installed `runpod` package

  python sdk/repro/output_timeout_retry.py --src ~/src/runpod-python \
      --latency 0.02 0.3 0.6 --out sdk/results/output_timeout_retry.json

#207 재현: Job.output(timeout=4) 가 약 34초 뒤 ConnectionError 를 내는 경우.
계정·API 키·외부 네트워크 없이 127.0.0.1 의 가짜 /status 서버로 실행한다.
"""

import argparse
import json
import shutil
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

STUB_INIT = "api_key = None\nendpoint_url_base = None\n"
STUB_ERROR = "class JobError(Exception):\n    pass\n"


def stub_from_source(src: Path) -> Path:
    """Copy runner.py and helpers.py from a source tree into a minimal package."""
    root = Path(tempfile.mkdtemp(prefix="rp207-"))
    pkg = root / "runpod"
    (pkg / "endpoint").mkdir(parents=True)
    (pkg / "__init__.py").write_text(STUB_INIT)
    (pkg / "error.py").write_text(STUB_ERROR)
    (pkg / "endpoint" / "__init__.py").write_text("")
    for name in ("runner.py", "helpers.py"):
        shutil.copy(src / "runpod" / "endpoint" / name, pkg / "endpoint" / name)
    return root


def run_once(latency: float, budget: float) -> dict:
    import runpod  # pylint: disable=import-outside-toplevel
    from runpod.endpoint.runner import Job, RunPodClient  # pylint: disable=import-outside-toplevel

    hits = []
    start = [0.0]

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # pylint: disable=invalid-name
            hits.append(round(time.monotonic() - start[0], 2))
            time.sleep(latency)
            body = json.dumps({"id": "j", "status": "IN_PROGRESS"}).encode()
            try:
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass  # the client already gave up on this request

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    runpod.api_key = "not-a-key"
    runpod.endpoint_url_base = f"http://127.0.0.1:{server.server_port}"
    job = Job("ep", "j", RunPodClient())

    start[0] = time.monotonic()
    try:
        job.output(timeout=budget)
        outcome = ["returned"]
    except Exception as exc:  # pylint: disable=broad-except
        outcome, cur = [], exc
        while cur is not None:
            outcome.append(type(cur).__name__)
            cur = cur.__cause__ or cur.__context__
    elapsed = round(time.monotonic() - start[0], 1)
    server.shutdown()
    return {
        "latency_s": latency,
        "timeout_arg": budget,
        "elapsed_s": elapsed,
        "exception_chain": list(dict.fromkeys(outcome)),
        "status_gets_at_s": hits,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", type=Path, help="runpod-python source tree")
    ap.add_argument("--label", help="name for this source in the output")
    ap.add_argument("--latency", type=float, nargs="+", default=[0.02, 0.3, 0.6])
    ap.add_argument("--timeout", type=float, default=4)
    ap.add_argument("--out", type=Path, help="merge results into this JSON file")
    args = ap.parse_args()

    if args.src:
        sys.path.insert(0, str(stub_from_source(args.src.expanduser())))
    import requests  # pylint: disable=import-outside-toplevel
    import urllib3  # pylint: disable=import-outside-toplevel

    runs = []
    for latency in args.latency:
        row = run_once(latency, args.timeout)
        runs.append(row)
        print(f"L={latency}s  {row['elapsed_s']}s  {' -> '.join(row['exception_chain'])}"
              f"  GETs at {row['status_gets_at_s']}")

    if args.out:
        label = args.label or (args.src.name if args.src else "installed")
        data = json.loads(args.out.read_text()) if args.out.exists() else {}
        data[label] = {
            "source": "source tree" if args.src else "installed package",
            "requests": requests.__version__,
            "urllib3": urllib3.__version__,
            "python": sys.version.split()[0],
            "runs": runs,
        }
        args.out.write_text(json.dumps(data, indent=1) + "\n")


if __name__ == "__main__":
    main()
