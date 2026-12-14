# Worker SDK — Code That Runs Inside the Container

[English](#english) | [한국어](#한국어)

> The half of the SDK that runs **inside your worker container**. The other half — calling and managing Runpod from your own machine — is in [client.md](./client.md).
>
> Read out of the installed SDK source and confirmed by running it. Checked against 1.11.0 and 1.12.0 — the handler contract is identical in both. Where behaviour is surprising, the observed output is included. The base text was checked against the 2.4.0 source on 2026-11-27; what no longer holds is under *Checked against 2.4.0*.
>
> SDK 중 **워커 컨테이너 안에서 도는** 절반입니다. 나머지 절반, 즉 내 컴퓨터에서 Runpod 을 호출하고 관리하는 부분은 [client.md](./client.md) 에 있습니다.
>
> 1.11.0 과 1.12.0 의 설치된 SDK 소스를 직접 읽고 실행해 확인했으며, 핸들러 계약은 두 버전이 동일합니다. 동작이 직관과 다른 부분은 실제 출력을 함께 실었습니다. 2026-11-27 에 본문을 2.4.0 소스와 다시 대조했고, 더는 맞지 않는 것은 *2.4.0 기준으로 다시 확인* 에 있습니다.

---

## English

### What this half contains

| Area | Modules | Roughly |
|---|---|---|
| Handler contract | `rp_job`, `worker`, `serverless/__init__` | 580 lines |
| Startup fitness checks | `rp_fitness`, `rp_gpu_fitness`, `rp_system_fitness` | 1,125 lines |
| Handler utilities | `rp_validator`, `rp_download`, `rp_upload`, `rp_model_cache`, `rp_progress` | 740 lines |
| Internals | `rp_scale`, `worker_state`, `rp_ping`, `rp_http` | 800 lines |
| Local development | `rp_fastapi`, `rp_debugger`, `rp_local` | 700 lines |

### What changed in 2.x

Read from the installed 2.1.0 source on 2026-11-05 and compared with 1.12.0. On 2026-11-25 the Lab 01 hello-worker was rebuilt with `runpod==2.4.0` (`docker.io/litkhai/hello-worker:v1.1.0-sdk2.4.0`) and run ([#136](https://github.com/litkhai/notes-on-runpod/issues/136)): the local `test_input.json` run passed; on a CPU Serverless endpoint (`cpu3c`, 2 vCPU) created over REST v2, `run_sync` from the 2.4.0 client returned `Hello, SDK 2.4!` in 7 s including the cold start; a job cancelled while queued made `job.output()` raise `JobError: job … CANCELLED`. The endpoint was deleted afterwards. Locally, a handler returning `float("nan")` completed on 1.12.0 (`{'x': nan}`) and failed on 2.4.0 (*return value must be json-serializable*). The labs' workers stay on `runpod~=1.12.0`, the version they were deployed and measured with.

| | 2.1.0 |
|---|---|
| The handler contract | Unchanged — `runpod.serverless.start({"handler": ...})`, the same `error` and `refresh_worker` handling, the same error payload fields |
| `register_prestart_hook(fn)` | New. Hooks run once before handler execution in queue, local-test and hosted-API modes, with an optional `prestart_timeout` in the `start()` config. Production queue intake continues while they run. Realtime mode rejects them; hosted-API mode needs `rp_api_concurrency=1` |
| Fitness checks at import | `import runpod` runs the startup fitness checks inside a Serverless worker process — not under `--test_input` or `--rp_serve_api`, and not in realtime mode |
| Handler logs in errors | `RUNPOD_LOG_CAPTURE=all` adds the last 16 KiB of stdout and stderr as `logs` in the error payload. The default, `auto`, does not for handlers |

Moving a worker to 2.x is a rebuild and a run, not a version bump: the image changes, so the measurements on these pages no longer describe it.

### From 2.1 to 2.4

Read from the 2.4.0 wheel on 2026-11-25 and compared with 2.1.0 ([#134](https://github.com/litkhai/notes-on-runpod/issues/134)).

| | 2.4.0 |
|---|---|
| JSON check | The job input, the handler's return value and each stream chunk must be finite JSON (`allow_nan=False`). `NaN`, `Infinity` or an object `json` cannot encode fails the job with an error instead of being sent; a result that fails at upload is reported as `SerializationError` |
| Next job during the upload | A finished job frees its slot before its result is sent, so the worker takes the next job while the upload (about 0.3 s per the SDK's comment) is in flight. At most 50 uploads overlap |
| `stopPod` in a result | Stops intake like `refresh_worker`, and earlier uploads land before it is sent |
| Local API server | A stream that errors returns `FAILED`; responses keep `null` fields |
| `VolumeCache` | Large files hydrate in ranges, with retry counts reported |

The handler contract is unchanged, apart from a bare `{}` return (see *Checked against 2.4.0*).

### Checked against 2.4.0

The rest of this page was read at 1.11.0 and 1.12.0. On 2026-11-27 each claim in it was checked against the source of the 2.4.0 wheel, the current release ([#166](https://github.com/litkhai/notes-on-runpod/issues/166)). Beyond the two tables above, these no longer hold; the rest still does. Read from source only — nothing in this table was run.

| Claim in the text | 2.4.0 |
|---|---|
| The fitness checks live in `rp_fitness`, `rp_gpu_fitness`, `rp_system_fitness` | Those names are aliases now; the code is in `runpod/_health/` (`fitness`, `system`, `gpu`, `cuda`), about 1,580 lines |
| The network check | A TCP connection to the host of `RUNPOD_WEBHOOK_GET_JOB`, else `api.runpod.ai:443`, three tries, run when the worker starts. 1.12 probed `8.8.8.8:53` |
| The CUDA init check and the GPU benchmark run when a GPU is present | Only when the handler has already imported torch or CuPy (for torch, with a CUDA context created); otherwise they are skipped. The SDK no longer imports torch itself |
| Environment variables | New: `RUNPOD_SKIP_FITNESS_CHECKS` turns off every check, built-in and registered; `RUNPOD_DEFER_FITNESS_CHECKS` skips the pass at import. Skip flags accept `1`, `true`, `yes` or `on`; 1.12 accepted only `true` |
| `log.secret` keeps the first and last character | Prints `name: [REDACTED]` whatever the value |
| Returning `{}` drops `output` | The result is `{"output": {}}`; `output` is dropped only next to `error` or `stopPod` |
| A generator handler under `test_input.json` returns the generator object | The return value fails the JSON check (*must be json-serializable*) and the local run exits with 1 |
| `boto3>=1.43.51` | `boto3>=1.44.2` |
| Private download URLs are refused | Still; `RUNPOD_ALLOW_PRIVATE_DOWNLOAD_URLS=true` turns the guard off, in 1.12 as well |

### From 2.4.0 to 2.4.1

Read from the 2.4.1 wheel (2026-12-01) on 2026-12-07 and compared with 2.4.0 ([#172](https://github.com/litkhai/notes-on-runpod/issues/172)); source only, nothing run. `rp_job`, `rp_local` and `_health/` did not change, so the handler contract and the fitness checks stay as above.

| | 2.4.1 |
|---|---|
| Result upload | Retried on connection errors and timeouts, three attempts; 2.4.0 dropped the result |
| A stopped job with `refresh_worker` | Stops intake and sends `{"error": "Job stopped before it finished; refreshing worker.", "stopPod": true}` |
| S3 upload | Multipart from 25 MiB with 25 MiB parts (2.4.0: 25 KiB); concurrency is the process's CPUs, at most 16. A bucket configured without `boto3` raises `ImportError` instead of writing locally |
| The 20 MB return tip | Measures the serialized size, so it fires; in 2.4.0 it measured the outer dict and never did |
| Local API concurrency | `--rp_api_concurrency` or `RUNPOD_REALTIME_CONCURRENCY` above 1 runs one uvicorn worker with a warning; 2.4.0 exited at startup |
| `clean()` | Also removes the files `download_files_from_urls` wrote; with `job_id`, only that job's |
| Zip downloads | Refused above 10,000 entries, above `RUNPOD_MAX_DOWNLOAD_BYTES` uncompressed, or with paths that escape; raises `UnsafeZipError` |
| Heartbeat | Its process is forked on Linux, so Python 3.14's forkserver default no longer re-runs `serverless.start()` |
| `VolumeCache` | Manifest and extraction made crash-safe; a source that changes mid-copy aborts the copy |

### Startup fitness checks

Before your handler is ever called, the worker validates the machine it landed on. If a check fails the process is killed with `os._exit(1)`, and the orchestrator places the job on a different worker rather than letting it fail slowly on bad hardware.

This is the largest part of the worker half — about 1,125 lines — and it runs whether or not you ask for it.

**What runs automatically**

| Check | When |
|---|---|
| Memory availability | Always |
| Disk space | Always |
| Network connectivity | Always |
| CUDA version | Only if a GPU is detected |
| CUDA device initialization | Only if a GPU is detected |
| GPU compute benchmark | Only if a GPU is detected |
| GPU health via a bundled test binary | Only if a GPU is detected |

**Tuning them**

Every threshold is an environment variable, so you set them on the endpoint rather than in code:

| Variable | Default |
|---|---|
| `RUNPOD_MIN_MEMORY_GB` | `4.0` |
| `RUNPOD_MIN_DISK_PERCENT` | `10.0` |
| `RUNPOD_MIN_CUDA_VERSION` | `11.8` |
| `RUNPOD_NETWORK_CHECK_TIMEOUT` | `5` |
| `RUNPOD_GPU_BENCHMARK_TIMEOUT` | `2` |
| `RUNPOD_GPU_TEST_TIMEOUT` | `30` |
| `RUNPOD_SKIP_GPU_CHECK` | unset — `true` disables the GPU check |
| `RUNPOD_SKIP_AUTO_SYSTEM_CHECKS` | unset — `true` disables the system checks |

**Adding your own**

```python
@runpod.serverless.register_fitness_check
def check_weights_present():
    if not os.path.exists("/runpod-volume/model.safetensors"):
        raise RuntimeError("model weights missing")
```

Async functions work too — the decorator detects them with `inspect.iscoroutinefunction()`. Raise to fail; returning normally passes.

> **Failure is `os._exit(1)`, not an exception.** No `finally` blocks, no cleanup handlers. That is deliberate — a worker that cannot serve should disappear immediately rather than linger and accept jobs.

> This is the difference between a job failing on your handler and never being routed to a broken worker at all. Worth a check for anything your handler assumes exists.

### The local API server

`--rp_serve_api` starts a FastAPI app that mimics the endpoint. Four routes, taken from the running server's own OpenAPI document:

| Route | Method |
|---|---|
| `/run` | POST |
| `/runsync` | POST |
| `/status/{job_id}` | **POST** |
| `/stream/{job_id}` | **POST** |

Interactive docs are served at `/`, not `/docs` — `/docs` is a 307 redirect to it.

> **`/status` takes POST locally and GET on the platform.** Verified: `GET /status/{id}` against the local server returns **405**, `POST` returns 200. The real API documents `GET /status/{id}`. A client written against one will fail against the other, so pick the method by target rather than by memory.

A fifth route, `POST /{RUNPOD_ENDPOINT_ID}/realtime`, appears only when `RUNPOD_ENDPOINT_ID` is set in the environment.

### How the SDK knows it is not in production

```python
IS_LOCAL_TEST = os.environ.get("RUNPOD_WEBHOOK_GET_JOB", None) is None
```

One environment variable decides it. The platform sets `RUNPOD_WEBHOOK_GET_JOB`; its absence means local. `rp_scale` reads the flag to decide whether your `jobs_fetcher` / `jobs_handler` overrides are honoured — outside a local test they are ignored, which is why those config keys appear to do nothing in production.

### Environment variables

**Set by the platform**, readable from your handler:

| Variable | Use |
|---|---|
| `RUNPOD_POD_ID` | Worker id. `worker_state` falls back to a random UUID locally |
| `RUNPOD_POD_HOSTNAME` | Host, included in the error payload on an exception |
| `RUNPOD_ENDPOINT_ID` | The endpoint this worker serves |
| `RUNPOD_AI_API_KEY` | Injected key for calling back into Runpod |
| `RUNPOD_WEBHOOK_GET_JOB` | Job queue URL — also the local/production flag above |
| `RUNPOD_WEBHOOK_PING` | Heartbeat target |
| `RUNPOD_WEBHOOK_POST_OUTPUT` | Where results go |
| `RUNPOD_WEBHOOK_POST_STREAM` | Where generator partials go |
| `RUNPOD_REALTIME_PORT`, `RUNPOD_REALTIME_CONCURRENCY` | Enable the realtime server |

**You set**, to tune behaviour:

| Variable | Default |
|---|---|
| `RUNPOD_PING_INTERVAL` | `10000` ms |
| `RUNPOD_LOG_LEVEL`, `RUNPOD_DEBUG_LEVEL`, `UVICORN_LOG_LEVEL` | — |
| `RUNPOD_MIN_MEMORY_GB` | `4.0` |
| `RUNPOD_MIN_DISK_PERCENT` | `10.0` |
| `RUNPOD_MIN_CUDA_VERSION` | `11.8` |
| `RUNPOD_NETWORK_CHECK_TIMEOUT` | `5` |
| `RUNPOD_GPU_BENCHMARK_TIMEOUT` | `2` |
| `RUNPOD_GPU_TEST_TIMEOUT` | `30` |
| `RUNPOD_SKIP_GPU_CHECK`, `RUNPOD_SKIP_AUTO_SYSTEM_CHECKS` | unset |

### What the heartbeat reports

`rp_ping` posts to `RUNPOD_WEBHOOK_PING` every `RUNPOD_PING_INTERVAL` milliseconds with two parameters:

```python
{"job_id": <ids currently in flight>, "runpod_version": "1.12.0"}
```

The job ids come from a shared mirror that `JobsProgress` updates as jobs start and finish, so the console's view of what a worker is doing comes from this, not from your handler.

### A fourth place a model can live

SDK 1.12.0 added `VolumeCache`, which sits between "download every cold start" and "bake it into the image". It mirrors chosen directories onto a mounted network volume and reconciles them on each use:

```python
from runpod.serverless import VolumeCache

with VolumeCache(dirs=["/root/.cache/huggingface"]):
    model = load_model()      # downloads land in the cached directory
```

On enter it hydrates the container from the volume; on exit it syncs new files back, on a background daemon thread by default with a process-exit hook so short runs still finish.

| | Endpoint **Model** field | `VolumeCache` |
|---|---|---|
| Scope | Hugging Face model ids | Any directory |
| Storage | Runpod's host cache | A network volume you attach |
| Set up | One console field | A network volume plus code |

It needs a network volume mounted at `/runpod-volume` and uses `RUNPOD_ENDPOINT_ID` to scope the mirror. With no volume attached every operation is a no-op, and it is best-effort throughout — a failure degrades to a cold worker rather than raising into your handler.

### Downloading caller-supplied URLs

`download_files_from_urls(job_id, urls)` fetches URLs from the job input to local files. Since 1.12.0 it refuses to reach private address space: loopback, link-local — including the `169.254.169.254` cloud metadata endpoint — RFC1918 ranges, and CGNAT `100.64.0.0/10`. Resolution is validated and the connection pinned to the checked IP, so a hostname that resolves to a private address is rejected rather than followed.

> If your handler legitimately fetched from an internal host, that stops working on 1.12.0. The change exists because a job input is attacker-controlled: without it, a caller could point your worker at instance metadata.

### Timing your handler

`--rp_debugger` collects timings and returns them inside the job output. Two ways to mark a span:

```python
from runpod.serverless.utils.rp_debugger import LineTimer, FunctionTimer

@FunctionTimer
def load_model(): ...

def handler(job):
    with LineTimer("preprocess"):
        ...
```

The flag adds an `rp_debugger` key to `output`, carrying `system_info` (os, processor, python version, SDK version), the collected `timestamps`, and a `ready_delay_ms`.

> **It does nothing locally.** The injection lives in `handle_job`, which only `rp_scale` — the production loop — calls. Both `rp_local` (plain `python handler.py`) and the `--rp_serve_api` simulator call `run_job` directly and bypass it. Verified: running a handler with `LineTimer` and `FunctionTimer` under `--rp_debugger` locally returns `{'output': {'answer': 42}}`, byte-identical to the run without the flag. Use it on a deployed endpoint.

### Uploading results

`boto3>=1.43.51` is a hard dependency of the `runpod` package, so the S3 helpers are always available.

```python
from runpod.serverless.utils import upload_file_to_bucket, upload_in_memory_object

url = upload_file_to_bucket("result.png", "/tmp/result.png")
url = upload_in_memory_object("result.png", png_bytes)
```

Credentials come from `BUCKET_ENDPOINT_URL`, `BUCKET_ACCESS_KEY_ID` and `BUCKET_SECRET_ACCESS_KEY`, or from a `bucket_creds` dict whose keys are `endpointUrl`, `accessId` and `accessSecret` — note those are not the env var names.

Two behaviours to know:

- **Multipart kicks in at 25 KiB**, with 25 KiB chunks and `max_concurrency` set to the CPU count. That is `1024 * 25`, not megabytes, so nearly every upload is chunked.
- **With no endpoint configured it writes to disk instead**, into a `local_upload/` directory, and logs a warning. Convenient locally; on a live endpoint it means your results go into a container that is about to disappear.

### Handler utilities

Small helpers that save writing the same code in every worker.

| Import | Use |
|---|---|
| `rp_validator.validate(input, schema)` | Types, defaults, `constraints` lambdas, rejects unexpected keys |
| `utils.download_files_from_urls(job_id, urls)` | Fetch caller-supplied URLs to local files |
| `utils.upload_file_to_bucket(name, path)` | Push a file to S3-compatible storage, get a URL back |
| `utils.upload_in_memory_object(name, bytes)` | Same, without touching disk |
| `rp_progress.progress_update(job, msg)` | Visible to the caller via `/status`, runs off-thread |
| `rp_cuda` | A little `torch.cuda`-shaped information without importing torch |

Upload reads its credentials from the environment, so the same handler works against any S3-compatible bucket:

```
BUCKET_ENDPOINT_URL
BUCKET_ACCESS_KEY_ID
BUCKET_SECRET_ACCESS_KEY
```

> **This is the answer to the 20 MB return limit.** Rather than returning a large payload, upload it and return the URL. If the bucket variables are absent the SDK falls back to writing locally, which is convenient in development and silently useless in production — check that they are set.

### The worker loop

`JobScaler` runs three coroutines concurrently for the life of the worker:

| Task | Job |
|---|---|
| `get_jobs` | Pulls from the queue into a bounded `asyncio.Queue` |
| `run_jobs` | Hands each job to your handler |
| `monitor_stop_signals` | Watches for per-job cancellation requests |

**Concurrency changes wait for the worker to drain.** `set_scale` calls your `concurrency_modifier`, and if the number changed it polls once a second until no jobs are in flight before swapping the queue:

```python
while self.current_occupancy() > 0:
    await asyncio.sleep(1)      # not safe to scale when jobs are in flight
```

So a modifier that reacts to load takes effect at the next idle moment, not immediately.

**A cancelled job cancels its task, not the worker.** `jobs_tasks` maps job ids to `asyncio.Task` objects, and `stop_job` calls `task.cancel()` on one of them. A `job.cancel()` from the client therefore raises `CancelledError` inside your handler at its next `await`, while other jobs on the same worker keep running. A synchronous handler with no `await` points cannot be interrupted this way.

**SIGTERM and SIGINT shut down gracefully.** `start()` installs handlers that set a shutdown event, so the loops finish rather than dying mid-job. It logs a warning instead if it is not running in the main thread.

### Logging

`RunPodLogger` has six levels — `NOTSET`, `TRACE`, `DEBUG`, `INFO`, `WARN`, `ERROR` — and defaults to `DEBUG`. `RUNPOD_LOG_LEVEL` sets it, falling back to `RUNPOD_DEBUG_LEVEL`.

**The output format switches on its own.** If `RUNPOD_ENDPOINT_ID` is set — which it is on the platform — every line is emitted as JSON:

```json
{"requestId": "<job id>", "message": "...", "level": "INFO"}
```

Locally you get `INFO   | message` instead. Same call, different shape, which is why console logs and local logs do not look alike.

Messages over **4096 characters** are truncated from the middle, leaving a `...TRUNCATED n CHARACTERS...` marker between the halves.

> The SDK's own comment above that code reads *"Truncate message over 10MB"*, but the constant is `MAX_MESSAGE_LENGTH = 4096`. Verified by logging a 4196-character string and watching it truncate. 4 KiB, not 10 MB — an easy limit to hit with a stack trace or a JSON dump.

2.x prints `name: [REDACTED]` whatever the value. In 1.x, `log.secret(name, value)` redacts everything but the first and last character:

```
log.secret("key", "sk-abcdef123456")   ->  key: s*************6
```

> It does not redact very short values. `"ab"` prints as `ab`, and `"a"` prints as `aa`, because the mask is `"*" * (len - 2)`. Not a practical problem for real credentials, but do not rely on it for anything short.

### Internals

| Module | What it does |
|---|---|
| `rp_ping` | Heartbeat, described above |
| `worker_state` | Job tracking and the `RUNPOD_*` variables. Source of `RUNPOD_POD_ID`, which the labs return as `worker_id` |
| `rp_scale` | The loop described above |
| `rp_http` | The worker's own HTTP path back to Runpod — separate from the client SDK's, and notably it does **not** carry the agent-detecting User-Agent |

### Local development

| Tool | Invocation |
|---|---|
| `rp_local` | Default. Reads `test_input.json`, runs one job, exits |
| `rp_fastapi` | `--rp_serve_api`. A uvicorn server mirroring the real endpoint's shape, with docs at `/docs` |
| `rp_debugger` | `--rp_debugger`. Attaches the SDK's timing debugger |

### The handler contract

```python
import runpod

def handler(job):
    return {"result": job["input"]["x"] * 2}

runpod.serverless.start({"handler": handler})
```

`start()` takes a config dict, not just a handler. `handler` is the only required key; the others are listed further down.

`start()` **does not return** — it takes over the process, polls Runpod's job queue, and calls your handler once per job. Anything after it never runs.

### What the handler receives

A dict with at least `id` and `input`. `job["input"]` is exactly the JSON object the caller sent under `"input"`.

```python
{"id": "abc-123", "input": {"name": "Runpod"}}
```

### What the handler returns

The SDK inspects your return value and **treats two dict keys as control signals**, not data. Verified by running each case:

| You return | SDK produces | Effect |
|---|---|---|
| `{"ok": True}` | `{"output": {"ok": True}}` | Normal success |
| `{"ok": False, "error": "bad input"}` | `{"output": {"ok": False}, "error": "bad input"}` | **Job is marked FAILED** |
| `{"ok": True, "refresh_worker": True}` | `{"output": {"ok": True}, "stopPod": True}` | Success, then the worker is recycled |
| `{}` | `{}` | The `output` key is dropped entirely in 1.x; 2.x returns `{"output": {}}` unless `error` or `stopPod` is set |
| `"just a string"` | `{"output": "just a string"}` | Non-dicts are wrapped |

<br>

> **`error` is not a normal field.** Putting an `error` key anywhere in a returned dict fails the job:
>
> ```
> DEBUG | run_job return: {'output': {'ok': False}, 'error': 'bad input'}
> ERROR | Job local_test failed with error: bad input
> ```
>
> That is usually what you want for genuine failures. But it means you cannot use `error` as an ordinary output field — `{"error": None}` would be popped, and `{"error": "warning text"}` would fail an otherwise successful job. Name it something else.

> **`refresh_worker` recycles the worker after the job.** Useful when a job leaves the process in a bad state — leaked GPU memory, a wedged library. It is also expensive: the next request pays a full cold start.

### Raising an exception

The SDK catches it. The worker survives, and the job fails with a JSON blob:

```json
{"error_type": "<class 'ValueError'>",
 "error_message": "boom",
 "error_traceback": "Traceback (most recent call last): ...",
 "hostname": "...", "worker_id": "...", "runpod_version": "1.12.0"}
```

> **The full traceback is returned to the caller**, including absolute file paths and source lines. Fine for a lab, worth thinking about for anything public — catch expected failures and return a controlled `error` string instead.

### Streaming with a generator

Yield instead of returning, and each partial is sent as its own `{"output": ...}`. Both sync and async generators work.

```python
def handler(job):
    for token in generate():
        yield {"token": token}

runpod.serverless.start({"handler": handler, "return_aggregate_stream": True})
```

`return_aggregate_stream: True` also makes the collected output available from `/runsync` and `/status`, instead of only over `/stream`.

> **Local testing does not exercise this.** Running with `test_input.json` routes through the non-streaming path, and the generator object is returned unconsumed:
> ```
> DEBUG | run_job return: {'output': <generator object gen at 0x...>}
> ```
> Test generators against a real endpoint, or via `--rp_serve_api`.

### Config keys `start()` accepts

| Key | Purpose |
|---|---|
| `handler` | Required. Sync, async, generator or async generator |
| `return_aggregate_stream` | Collect generator output so `/runsync` and `/status` can return it |
| `concurrency_modifier` | `fn(current: int) -> int`, letting one worker take several jobs at once |
| `rp_args` | Populated from CLI flags; you rarely set this yourself |

`jobs_fetcher`, `jobs_handler`, `stop_signals_fetcher` and their timeouts also exist, but the SDK ignores overrides unless it is running as a local test.

### Concurrency

By default a worker handles one job at a time. For I/O-bound handlers that wastes the GPU:

```python
def concurrency_modifier(current: int) -> int:
    return 4

runpod.serverless.start({"handler": handler, "concurrency_modifier": concurrency_modifier})
```

The function is called by the scaler, so concurrency can react to load or memory rather than being fixed.

### Progress updates

```python
from runpod.serverless.modules.rp_progress import progress_update

def handler(job):
    progress_update(job, "loading model")
    ...
```

Callers see it in `/status`. It runs on a background thread, so it does not block the handler.

### Input validation

The SDK ships a schema validator, which saves hand-writing the same checks:

```python
from runpod.serverless.utils.rp_validator import validate

SCHEMA = {
    "name": {"type": str, "required": False, "default": "World"},
    "count": {"type": int, "required": True, "constraints": lambda c: 1 <= c <= 10},
}

def handler(job):
    v = validate(job["input"], SCHEMA)
    if "errors" in v:
        return {"error": v["errors"]}
    job_input = v["validated_input"]
```

It checks types, applies defaults, enforces `constraints` lambdas, and rejects unexpected keys.

### Other utilities

| Import | Purpose |
|---|---|
| `runpod.serverless.utils.download_files_from_urls` | Fetch caller-supplied URLs to local files |
| `runpod.serverless.utils.upload_file_to_bucket` | Push large results to S3 and return a URL |
| `runpod.serverless.register_fitness_check` | Startup checks; a failure exits the worker so the orchestrator restarts it |

> **Return bodies over 20 MB** trigger an SDK tip recommending S3 upload instead. It is a log line, not an enforced limit, but treat it as one.

### Local test flags

| Flag | Effect |
|---|---|
| *(none)* | Runs `test_input.json` once, then exits |
| `--rp_serve_api` | Serves a local API on `http://localhost:8000` matching the real endpoint's shape |
| `--rp_api_port` / `--rp_api_host` | Change where it binds |
| `--rp_api_concurrency` | Uvicorn workers |
| `--rp_log_level` | `ERROR`, `WARN`, `INFO`, `DEBUG` |
| `--rp_debugger` | Attach the SDK debugger |

---

## 한국어

### 이 절반에 무엇이 있는가

| 영역 | 모듈 | 대략 |
|---|---|---|
| Handler 계약 | `rp_job`, `worker`, `serverless/__init__` | 580줄 |
| 기동 시 fitness check | `rp_fitness`, `rp_gpu_fitness`, `rp_system_fitness` | 1,125줄 |
| Handler 유틸리티 | `rp_validator`, `rp_download`, `rp_upload`, `rp_model_cache`, `rp_progress` | 740줄 |
| 내부 동작 | `rp_scale`, `worker_state`, `rp_ping`, `rp_http` | 800줄 |
| 로컬 개발 | `rp_fastapi`, `rp_debugger`, `rp_local` | 700줄 |

### 2.x 에서 바뀐 것

2026-11-05 에 설치된 2.1.0 소스를 읽고 1.12.0 과 비교했습니다. 2026-11-25 에 실습 01 hello-worker 를 `runpod==2.4.0` 으로 다시 빌드해 (`docker.io/litkhai/hello-worker:v1.1.0-sdk2.4.0`) 실행했습니다 ([#136](https://github.com/litkhai/notes-on-runpod/issues/136)). 로컬 `test_input.json` 실행은 통과했고, REST v2 로 만든 CPU Serverless 엔드포인트 (`cpu3c`, vCPU 2개) 에서 2.4.0 클라이언트의 `run_sync` 가 콜드 스타트를 포함해 7초 만에 `Hello, SDK 2.4!` 를 돌려줬습니다. 대기 중에 취소한 작업에서는 `job.output()` 이 `JobError: job … CANCELLED` 를 던졌습니다. 엔드포인트는 끝난 뒤 지웠습니다. 로컬에서 `float("nan")` 을 돌려주는 핸들러는 1.12.0 에서는 완료 (`{'x': nan}`), 2.4.0 에서는 실패 (*return value must be json-serializable*) 했습니다. 실습 워커는 배포하고 측정한 버전인 `runpod~=1.12.0` 에 그대로 둡니다.

| | 2.1.0 |
|---|---|
| 핸들러 계약 | 그대로 — `runpod.serverless.start({"handler": ...})`, 같은 `error` · `refresh_worker` 처리, 같은 오류 페이로드 필드 |
| `register_prestart_hook(fn)` | 신규. 큐, 로컬 테스트, 호스팅 API 모드에서 핸들러 실행 전에 한 번 실행되며, `start()` 설정에 `prestart_timeout` 을 줄 수 있습니다. 프로덕션에서는 훅이 도는 동안에도 큐에서 작업을 받습니다. realtime 모드는 거부하고, 호스팅 API 모드는 `rp_api_concurrency=1` 이 필요합니다 |
| import 시 fitness check | Serverless 워커 프로세스 안에서는 `import runpod` 가 기동 fitness check 를 실행합니다. `--test_input`, `--rp_serve_api`, realtime 모드에서는 하지 않습니다 |
| 오류에 담기는 핸들러 로그 | `RUNPOD_LOG_CAPTURE=all` 이면 stdout · stderr 의 마지막 16 KiB 가 오류 페이로드에 `logs` 로 들어갑니다. 기본값 `auto` 는 핸들러에 대해 하지 않습니다 |

워커를 2.x 로 옮기는 것은 버전 숫자만 바꾸는 일이 아니라 재빌드와 재실행입니다. 이미지가 바뀌므로 이 페이지의 측정값은 더 이상 그 워커를 설명하지 않습니다.

### 2.1 에서 2.4 로

2026-11-25 에 2.4.0 휠을 읽고 2.1.0 과 비교했습니다 ([#134](https://github.com/litkhai/notes-on-runpod/issues/134)).

| | 2.4.0 |
|---|---|
| JSON 검사 | 작업 입력, 핸들러 반환값, 스트림 조각은 유한한 JSON 이어야 합니다 (`allow_nan=False`). `NaN`, `Infinity`, `json` 이 인코딩하지 못하는 객체는 전송되지 않고 작업이 오류로 끝납니다. 업로드 단계에서 실패한 결과는 `SerializationError` 로 보고됩니다 |
| 업로드 중 다음 작업 | 끝난 작업은 결과를 보내기 전에 슬롯을 비우므로, 업로드 (SDK 주석 기준 약 0.3초) 가 진행되는 동안 다음 작업을 받습니다. 동시에 진행되는 업로드는 최대 50개 |
| 결과의 `stopPod` | `refresh_worker` 처럼 작업 수신을 멈추고, 앞선 업로드가 끝난 뒤 보냅니다 |
| 로컬 API 서버 | 오류가 난 스트림은 `FAILED` 를 돌려주고, 응답에서 `null` 필드를 지우지 않습니다 |
| `VolumeCache` | 큰 파일을 구간 단위로 가져오고 재시도 횟수를 보고합니다 |

핸들러 계약은 그대로입니다. 단, `{}` 만 반환할 때는 다릅니다 (*2.4.0 기준으로 다시 확인* 참고).

### 2.4.0 기준으로 다시 확인

이 문서의 나머지는 1.11.0 과 1.12.0 에서 읽었습니다. 2026-11-27 에 그 내용을 현재 릴리스인 2.4.0 휠의 소스와 하나씩 대조했습니다 ([#166](https://github.com/litkhai/notes-on-runpod/issues/166)). 위의 두 표 말고 더는 맞지 않는 것은 아래와 같고, 나머지는 그대로 맞습니다. 소스만 읽었으며 이 표의 내용은 실행하지 않았습니다.

| 본문의 주장 | 2.4.0 |
|---|---|
| fitness check 는 `rp_fitness` · `rp_gpu_fitness` · `rp_system_fitness` 에 있음 | 이제 그 이름은 별칭이고, 코드는 `runpod/_health/` (`fitness`, `system`, `gpu`, `cuda`) 에 약 1,580줄로 있습니다 |
| 네트워크 검사 | `RUNPOD_WEBHOOK_GET_JOB` 의 호스트, 없으면 `api.runpod.ai:443` 으로 TCP 연결을 3번까지 시도하며, 워커가 시작할 때 돕니다. 1.12 는 `8.8.8.8:53` 을 확인했습니다 |
| GPU 가 있으면 CUDA 초기화 검사와 GPU 벤치마크가 돎 | 핸들러가 이미 torch 나 CuPy 를 import 했을 때만 (torch 는 CUDA 컨텍스트까지 만든 경우) 돌고, 아니면 건너뜁니다. SDK 가 직접 torch 를 import 하지 않습니다 |
| 환경변수 | 새로 생김: `RUNPOD_SKIP_FITNESS_CHECKS` 는 내장·등록된 검사를 모두 끄고, `RUNPOD_DEFER_FITNESS_CHECKS` 는 import 시점 검사를 건너뜁니다. 건너뛰기 플래그는 `1`, `true`, `yes`, `on` 을 받습니다. 1.12 는 `true` 만 받았습니다 |
| `log.secret` 은 첫 글자와 마지막 글자를 남김 | 값과 상관없이 `name: [REDACTED]` 를 출력합니다 |
| `{}` 를 반환하면 `output` 이 사라짐 | 결과는 `{"output": {}}` 입니다. `output` 은 `error` 나 `stopPod` 가 함께 있을 때만 사라집니다 |
| `test_input.json` 으로 돌린 제너레이터 핸들러는 제너레이터 객체를 돌려줌 | 반환값이 JSON 검사에 걸려 (*must be json-serializable*) 로컬 실행이 1 로 끝납니다 |
| `boto3>=1.43.51` | `boto3>=1.44.2` |
| 사설 주소 다운로드 URL 은 거부됨 | 여전히 그렇습니다. `RUNPOD_ALLOW_PRIVATE_DOWNLOAD_URLS=true` 로 이 보호를 끌 수 있고, 1.12 도 같았습니다 |

### 2.4.0 에서 2.4.1 로

2026-12-07 에 2.4.1 휠 (2026-12-01) 을 읽고 2.4.0 과 비교했습니다 ([#172](https://github.com/litkhai/notes-on-runpod/issues/172)). 소스만 읽었고 실행하지 않았습니다. `rp_job`, `rp_local`, `_health/` 는 바뀌지 않아 핸들러 계약과 fitness check 는 위와 같습니다.

| | 2.4.1 |
|---|---|
| 결과 업로드 | 연결 오류와 타임아웃에서 3번까지 재시도. 2.4.0 은 결과를 버렸습니다 |
| `refresh_worker` 가 켜진 채 중지된 작업 | 작업 수신을 멈추고 `{"error": "Job stopped before it finished; refreshing worker.", "stopPod": true}` 를 보냅니다 |
| S3 업로드 | 25 MiB 부터 25 MiB 조각으로 멀티파트 (2.4.0: 25 KiB). 동시성은 프로세스의 CPU 수, 최대 16. `boto3` 없이 버킷을 설정하면 로컬에 쓰는 대신 `ImportError` |
| 20 MB 반환 팁 | 직렬화한 크기를 재므로 실제로 뜹니다. 2.4.0 은 바깥 dict 를 재서 뜨지 않았습니다 |
| 로컬 API 동시성 | `--rp_api_concurrency` 나 `RUNPOD_REALTIME_CONCURRENCY` 가 1보다 크면 경고와 함께 uvicorn 워커 하나로 돕니다. 2.4.0 은 시작할 때 종료했습니다 |
| `clean()` | `download_files_from_urls` 가 쓴 파일도 지웁니다. `job_id` 를 주면 그 작업 것만 |
| zip 다운로드 | 항목 10,000개 초과, 압축 해제 크기 `RUNPOD_MAX_DOWNLOAD_BYTES` 초과, 경로 이탈이면 거부하고 `UnsafeZipError` |
| 하트비트 | Linux 에서 fork 로 프로세스를 만들어, Python 3.14 의 forkserver 기본값 때문에 `serverless.start()` 가 다시 도는 일이 없습니다 |
| `VolumeCache` | 매니페스트와 압축 해제가 비정상 종료에 안전해졌고, 복사 중 원본이 바뀌면 복사를 중단합니다 |

### 기동 시 fitness check

핸들러가 호출되기 전에, 워커는 자기가 배치된 머신을 검증합니다. 검사가 실패하면 프로세스가 `os._exit(1)` 로 종료되고, 오케스트레이터는 그 작업을 다른 워커에 배치합니다. 불량 하드웨어 위에서 천천히 실패하게 두지 않는 것입니다.

워커 절반에서 가장 큰 부분(약 1,125줄)이며, 요청하지 않아도 실행됩니다.

**자동으로 실행되는 검사**

| 검사 | 조건 |
|---|---|
| 메모리 가용량 | 항상 |
| 디스크 여유 공간 | 항상 |
| 네트워크 연결 | 항상 |
| CUDA 버전 | GPU 가 감지될 때만 |
| CUDA 디바이스 초기화 | GPU 가 감지될 때만 |
| GPU 연산 벤치마크 | GPU 가 감지될 때만 |
| 번들 테스트 바이너리를 통한 GPU 헬스 | GPU 가 감지될 때만 |

**조정 방법**

모든 임계값이 환경변수라서, 코드가 아니라 엔드포인트에서 설정합니다.

| 변수 | 기본값 |
|---|---|
| `RUNPOD_MIN_MEMORY_GB` | `4.0` |
| `RUNPOD_MIN_DISK_PERCENT` | `10.0` |
| `RUNPOD_MIN_CUDA_VERSION` | `11.8` |
| `RUNPOD_NETWORK_CHECK_TIMEOUT` | `5` |
| `RUNPOD_GPU_BENCHMARK_TIMEOUT` | `2` |
| `RUNPOD_GPU_TEST_TIMEOUT` | `30` |
| `RUNPOD_SKIP_GPU_CHECK` | 미설정 — `true` 면 GPU 검사 비활성화 |
| `RUNPOD_SKIP_AUTO_SYSTEM_CHECKS` | 미설정 — `true` 면 시스템 검사 비활성화 |

**직접 추가하기**

```python
@runpod.serverless.register_fitness_check
def check_weights_present():
    if not os.path.exists("/runpod-volume/model.safetensors"):
        raise RuntimeError("model weights missing")
```

비동기 함수도 됩니다. 데코레이터가 `inspect.iscoroutinefunction()` 으로 판별합니다. 실패시키려면 예외를 던지고, 정상 반환하면 통과입니다.

> **실패는 예외가 아니라 `os._exit(1)` 입니다.** `finally` 블록도, 정리 핸들러도 실행되지 않습니다. 의도된 동작입니다. 서비스할 수 없는 워커는 남아서 작업을 받는 대신 즉시 사라져야 하니까요.

> 이것이 "핸들러에서 작업이 실패하는 것" 과 "망가진 워커로 아예 라우팅되지 않는 것" 의 차이입니다. 핸들러가 존재를 전제하는 것이 있다면 검사를 하나 추가할 가치가 있습니다.

### 로컬 API 서버

`--rp_serve_api` 는 엔드포인트를 흉내 내는 FastAPI 앱을 띄웁니다. 라우트는 네 개이며, 실행 중인 서버의 OpenAPI 문서에서 그대로 가져온 것입니다.

| 경로 | 메서드 |
|---|---|
| `/run` | POST |
| `/runsync` | POST |
| `/status/{job_id}` | **POST** |
| `/stream/{job_id}` | **POST** |

인터랙티브 문서는 `/docs` 가 아니라 `/` 에서 제공됩니다. `/docs` 는 그쪽으로 가는 307 리다이렉트입니다.

> **`/status` 는 로컬에서 POST, 플랫폼에서 GET 입니다.** 확인 결과 로컬 서버에 `GET /status/{id}` 를 보내면 **405**, `POST` 는 200 입니다. 실제 API 는 `GET /status/{id}` 로 문서화돼 있습니다. 한쪽 기준으로 작성한 클라이언트는 다른 쪽에서 실패하므로, 메서드는 기억이 아니라 대상에 맞춰 골라야 합니다.

다섯 번째 라우트 `POST /{RUNPOD_ENDPOINT_ID}/realtime` 은 환경변수 `RUNPOD_ENDPOINT_ID` 가 설정돼 있을 때만 등록됩니다.

### SDK 는 프로덕션이 아님을 어떻게 아는가

```python
IS_LOCAL_TEST = os.environ.get("RUNPOD_WEBHOOK_GET_JOB", None) is None
```

환경변수 하나로 판별합니다. 플랫폼이 `RUNPOD_WEBHOOK_GET_JOB` 을 설정하고, 없으면 로컬입니다. `rp_scale` 이 이 플래그를 보고 `jobs_fetcher` / `jobs_handler` 덮어쓰기를 반영할지 결정합니다. 로컬 테스트가 아니면 무시되며, 그래서 이 설정 키들이 프로덕션에서는 아무 효과가 없어 보입니다.

### 환경변수

**플랫폼이 설정**하며 핸들러에서 읽을 수 있는 것들:

| 변수 | 용도 |
|---|---|
| `RUNPOD_POD_ID` | 워커 id. 로컬에서는 `worker_state` 가 랜덤 UUID 로 대체 |
| `RUNPOD_POD_HOSTNAME` | 호스트. 예외 발생 시 오류 payload 에 포함됨 |
| `RUNPOD_ENDPOINT_ID` | 이 워커가 서빙하는 엔드포인트 |
| `RUNPOD_AI_API_KEY` | Runpod 으로 되돌아 호출할 때 쓰도록 주입되는 키 |
| `RUNPOD_WEBHOOK_GET_JOB` | 작업 큐 URL. 위의 로컬/프로덕션 판별 기준이기도 함 |
| `RUNPOD_WEBHOOK_PING` | 하트비트 대상 |
| `RUNPOD_WEBHOOK_POST_OUTPUT` | 결과가 가는 곳 |
| `RUNPOD_WEBHOOK_POST_STREAM` | 제너레이터 조각이 가는 곳 |
| `RUNPOD_REALTIME_PORT`, `RUNPOD_REALTIME_CONCURRENCY` | realtime 서버 활성화 |

**내가 설정**해 동작을 조정하는 것들:

| 변수 | 기본값 |
|---|---|
| `RUNPOD_PING_INTERVAL` | `10000` ms |
| `RUNPOD_LOG_LEVEL`, `RUNPOD_DEBUG_LEVEL`, `UVICORN_LOG_LEVEL` | — |
| `RUNPOD_MIN_MEMORY_GB` | `4.0` |
| `RUNPOD_MIN_DISK_PERCENT` | `10.0` |
| `RUNPOD_MIN_CUDA_VERSION` | `11.8` |
| `RUNPOD_NETWORK_CHECK_TIMEOUT` | `5` |
| `RUNPOD_GPU_BENCHMARK_TIMEOUT` | `2` |
| `RUNPOD_GPU_TEST_TIMEOUT` | `30` |
| `RUNPOD_SKIP_GPU_CHECK`, `RUNPOD_SKIP_AUTO_SYSTEM_CHECKS` | 미설정 |

### 하트비트가 보고하는 것

`rp_ping` 은 `RUNPOD_PING_INTERVAL` 밀리초마다 `RUNPOD_WEBHOOK_PING` 으로 두 개의 파라미터를 보냅니다.

```python
{"job_id": <진행 중인 작업 id 들>, "runpod_version": "1.12.0"}
```

작업 id 는 `JobsProgress` 가 작업 시작·종료에 따라 갱신하는 공유 미러에서 옵니다. 즉 콘솔이 워커가 무엇을 하는지 아는 경로는 핸들러가 아니라 이 하트비트입니다.

### 모델이 있을 수 있는 네 번째 장소

SDK 1.12.0 에 `VolumeCache` 가 추가됐습니다. "콜드 스타트마다 다운로드" 와 "이미지에 굽기" 사이에 있는 선택지입니다. 지정한 디렉토리를 마운트된 네트워크 볼륨에 미러링하고 사용할 때마다 맞춥니다.

```python
from runpod.serverless import VolumeCache

with VolumeCache(dirs=["/root/.cache/huggingface"]):
    model = load_model()      # 다운로드가 캐시 디렉토리에 떨어진다
```

진입 시 볼륨에서 컨테이너로 채우고, 종료 시 새 파일을 볼륨으로 되돌립니다. 기본값은 백그라운드 데몬 스레드이며, 프로세스 종료 훅이 있어 짧게 끝나는 실행에서도 동기화가 완료됩니다.

| | 엔드포인트 **Model** 필드 | `VolumeCache` |
|---|---|---|
| 범위 | Hugging Face 모델 ID | 임의의 디렉토리 |
| 저장 위치 | Runpod 호스트 캐시 | 내가 붙인 네트워크 볼륨 |
| 설정 | 콘솔 필드 하나 | 네트워크 볼륨 + 코드 |

`/runpod-volume` 에 마운트된 네트워크 볼륨이 필요하며, 미러 범위를 나누는 데 `RUNPOD_ENDPOINT_ID` 를 씁니다. 볼륨이 없으면 모든 동작이 no-op 이고, 전 구간이 best-effort 라서 실패해도 핸들러로 예외가 올라오지 않고 그냥 콜드 워커로 떨어집니다.

### 호출자가 준 URL 다운로드

`download_files_from_urls(job_id, urls)` 는 작업 입력의 URL 을 로컬 파일로 받아옵니다. 1.12.0 부터 사설 주소 대역 접근을 거부합니다 — 루프백, 링크로컬(`169.254.169.254` 클라우드 메타데이터 포함), RFC1918 대역, 그리고 CGNAT `100.64.0.0/10`. 이름 해석 결과를 검증하고 확인된 IP 로 연결을 고정하므로, 사설 주소로 해석되는 호스트명은 따라가지 않고 거부합니다.

> 내부 호스트에서 정당하게 받아오던 핸들러라면 1.12.0 에서 동작이 멈춥니다. 작업 입력은 공격자가 제어할 수 있는 값이기 때문에 들어간 변경입니다. 이것이 없으면 호출자가 워커를 인스턴스 메타데이터로 향하게 할 수 있습니다.

### 핸들러 시간 재기

`--rp_debugger` 는 타이밍을 수집해 작업 출력에 실어 반환합니다. 구간을 표시하는 방법은 두 가지입니다.

```python
from runpod.serverless.utils.rp_debugger import LineTimer, FunctionTimer

@FunctionTimer
def load_model(): ...

def handler(job):
    with LineTimer("preprocess"):
        ...
```

이 플래그는 `output` 에 `rp_debugger` 키를 추가하며, 그 안에 `system_info`(os, 프로세서, python 버전, SDK 버전), 수집된 `timestamps`, 그리고 `ready_delay_ms` 가 담깁니다.

> **로컬에서는 아무 효과가 없습니다.** 주입 코드가 `handle_job` 안에 있는데, 이 함수는 프로덕션 루프인 `rp_scale` 만 호출합니다. `rp_local`(그냥 `python handler.py`)도 `--rp_serve_api` 시뮬레이터도 `run_job` 을 직접 호출해 이 경로를 건너뜁니다. 확인 결과, `LineTimer` 와 `FunctionTimer` 를 쓴 핸들러를 로컬에서 `--rp_debugger` 로 실행하면 `{'output': {'answer': 42}}` 가 나오며, 플래그 없이 실행한 것과 완전히 동일합니다. 배포된 엔드포인트에서 쓰세요.

### 결과물 업로드

`boto3>=1.43.51` 이 `runpod` 패키지의 필수 의존성이라 S3 헬퍼는 항상 사용 가능합니다.

```python
from runpod.serverless.utils import upload_file_to_bucket, upload_in_memory_object

url = upload_file_to_bucket("result.png", "/tmp/result.png")
url = upload_in_memory_object("result.png", png_bytes)
```

자격 증명은 `BUCKET_ENDPOINT_URL`, `BUCKET_ACCESS_KEY_ID`, `BUCKET_SECRET_ACCESS_KEY` 에서 오거나, `endpointUrl` · `accessId` · `accessSecret` 를 키로 갖는 `bucket_creds` 딕셔너리로 넘깁니다. 환경변수 이름과 다르다는 점에 주의하세요.

알아둘 동작 두 가지입니다.

- **멀티파트가 25 KiB 에서 시작됩니다.** 청크도 25 KiB, `max_concurrency` 는 CPU 개수입니다. `1024 * 25` 이지 메가바이트가 아니라서, 사실상 거의 모든 업로드가 청크로 나뉩니다.
- **엔드포인트가 설정돼 있지 않으면 디스크에 씁니다.** `local_upload/` 디렉토리에 저장하고 경고를 남깁니다. 로컬에서는 편하지만, 실제 엔드포인트에서는 곧 사라질 컨테이너 안에 결과물을 넣는다는 뜻입니다.

### Handler 유틸리티

워커마다 같은 코드를 반복해서 쓰지 않게 해주는 작은 도구들입니다.

| import | 용도 |
|---|---|
| `rp_validator.validate(input, schema)` | 타입, 기본값, `constraints` 람다, 예상치 못한 키 거부 |
| `utils.download_files_from_urls(job_id, urls)` | 호출자가 준 URL 을 로컬 파일로 |
| `utils.upload_file_to_bucket(name, path)` | S3 호환 스토리지에 파일을 올리고 URL 을 받음 |
| `utils.upload_in_memory_object(name, bytes)` | 디스크를 거치지 않고 동일 작업 |
| `rp_progress.progress_update(job, msg)` | `/status` 로 호출자에게 노출. 별도 스레드에서 실행 |
| `rp_cuda` | torch 를 import 하지 않고 `torch.cuda` 형태의 정보를 조금 |

업로드는 자격 증명을 환경변수에서 읽으므로, 같은 핸들러가 어떤 S3 호환 버킷에서도 동작합니다.

```
BUCKET_ENDPOINT_URL
BUCKET_ACCESS_KEY_ID
BUCKET_SECRET_ACCESS_KEY
```

> **20MB 반환 제한에 대한 답이 이것입니다.** 큰 결과물을 반환하는 대신 업로드하고 URL 을 돌려주세요. 버킷 변수가 없으면 SDK 가 로컬 저장으로 폴백하는데, 개발에는 편하지만 프로덕션에서는 조용히 무용지물이 됩니다. 설정 여부를 확인하세요.

### 워커 루프

`JobScaler` 는 워커가 사는 동안 코루틴 세 개를 동시에 돌립니다.

| 태스크 | 역할 |
|---|---|
| `get_jobs` | 큐에서 가져와 크기 제한된 `asyncio.Queue` 에 넣음 |
| `run_jobs` | 각 작업을 핸들러에 넘김 |
| `monitor_stop_signals` | 작업별 취소 요청을 감시 |

**동시성 변경은 워커가 빌 때까지 기다립니다.** `set_scale` 이 `concurrency_modifier` 를 호출하고, 값이 바뀌었으면 진행 중인 작업이 없어질 때까지 1초 간격으로 확인한 뒤에 큐를 교체합니다.

```python
while self.current_occupancy() > 0:
    await asyncio.sleep(1)      # 작업이 진행 중일 때 스케일 변경은 안전하지 않다
```

따라서 부하에 반응하는 modifier 는 즉시가 아니라 다음 유휴 시점에 적용됩니다.

**작업 취소는 워커가 아니라 그 작업의 태스크만 취소합니다.** `jobs_tasks` 가 작업 id 를 `asyncio.Task` 에 매핑하고, `stop_job` 이 그중 하나에 `task.cancel()` 을 호출합니다. 클라이언트의 `job.cancel()` 은 핸들러의 다음 `await` 지점에서 `CancelledError` 를 일으키며, 같은 워커의 다른 작업은 계속 돕니다. `await` 지점이 없는 동기 핸들러는 이 방식으로 중단되지 않습니다.

**SIGTERM 과 SIGINT 는 정상 종료로 처리됩니다.** `start()` 가 종료 이벤트를 세팅하는 핸들러를 등록하므로, 루프가 작업 중간에 죽지 않고 마무리됩니다. 메인 스레드가 아니면 경고만 남깁니다.

### 로깅

`RunPodLogger` 의 레벨은 여섯 개입니다 — `NOTSET`, `TRACE`, `DEBUG`, `INFO`, `WARN`, `ERROR` — 기본값은 `DEBUG` 입니다. `RUNPOD_LOG_LEVEL` 로 설정하며, 없으면 `RUNPOD_DEBUG_LEVEL` 을 봅니다.

**출력 형식이 스스로 바뀝니다.** 플랫폼에서는 설정돼 있는 `RUNPOD_ENDPOINT_ID` 가 있으면 모든 줄이 JSON 으로 출력됩니다.

```json
{"requestId": "<job id>", "message": "...", "level": "INFO"}
```

로컬에서는 대신 `INFO   | message` 형태입니다. 같은 호출인데 형태가 다르며, 콘솔 로그와 로컬 로그가 달라 보이는 이유입니다.

**4096자**를 넘는 메시지는 가운데를 잘라내고 `...TRUNCATED n CHARACTERS...` 표시를 남깁니다.

> 해당 코드 위의 SDK 주석은 *"Truncate message over 10MB"* 라고 적혀 있지만 상수는 `MAX_MESSAGE_LENGTH = 4096` 입니다. 4196자 문자열을 로깅해 잘리는 것을 확인했습니다. 10MB 가 아니라 4 KiB 이며, 스택 트레이스나 JSON 덤프면 쉽게 넘습니다.

2.x 는 값과 상관없이 `name: [REDACTED]` 를 출력합니다. 1.x 의 `log.secret(name, value)` 는 첫 글자와 마지막 글자만 남기고 가립니다.

```
log.secret("key", "sk-abcdef123456")   ->  key: s*************6
```

> 아주 짧은 값은 가리지 못합니다. 마스크가 `"*" * (len - 2)` 라서 `"ab"` 는 `ab` 로, `"a"` 는 `aa` 로 출력됩니다. 실제 자격 증명에서는 문제되지 않지만, 짧은 값에 의존하지 마세요.

### 내부 동작

| 모듈 | 하는 일 |
|---|---|
| `rp_ping` | 위에서 설명한 하트비트 |
| `worker_state` | 작업 추적과 `RUNPOD_*` 변수. 실습이 `worker_id` 로 반환하는 `RUNPOD_POD_ID` 의 출처 |
| `rp_scale` | 위에서 설명한 루프 |
| `rp_http` | 워커가 Runpod 으로 되돌아가는 자체 HTTP 경로. 클라이언트 SDK 와 별개이며, 에이전트를 감지하는 User-Agent 를 **싣지 않음** |

### 로컬 개발

| 도구 | 실행 방법 |
|---|---|
| `rp_local` | 기본값. `test_input.json` 을 읽어 작업 1건 실행 후 종료 |
| `rp_fastapi` | `--rp_serve_api`. 실제 엔드포인트 형태를 그대로 흉내 내는 uvicorn 서버, `/docs` 제공 |
| `rp_debugger` | `--rp_debugger`. SDK 타이밍 디버거 연결 |

### Handler 계약

```python
import runpod

def handler(job):
    return {"result": job["input"]["x"] * 2}

runpod.serverless.start({"handler": handler})
```

`start()` 는 핸들러가 아니라 **설정 딕셔너리**를 받습니다. 필수 키는 `handler` 하나이고 나머지는 아래에 정리했습니다.

`start()` 는 **반환하지 않습니다.** 프로세스를 넘겨받아 Runpod 작업 큐를 폴링하며 작업마다 핸들러를 호출합니다. 이 줄 아래 코드는 실행되지 않습니다.

### 핸들러가 받는 것

최소한 `id` 와 `input` 을 가진 딕셔너리입니다. `job["input"]` 은 호출자가 `"input"` 아래에 보낸 JSON 객체 그대로입니다.

```python
{"id": "abc-123", "input": {"name": "Runpod"}}
```

### 핸들러가 반환하는 것

SDK 는 반환값을 검사해서 **딕셔너리의 특정 키 두 개를 데이터가 아니라 제어 신호로 취급합니다.** 각 경우를 직접 실행해 확인했습니다.

| 반환값 | SDK 가 만드는 결과 | 효과 |
|---|---|---|
| `{"ok": True}` | `{"output": {"ok": True}}` | 정상 성공 |
| `{"ok": False, "error": "bad input"}` | `{"output": {"ok": False}, "error": "bad input"}` | **작업이 실패로 표시됨** |
| `{"ok": True, "refresh_worker": True}` | `{"output": {"ok": True}, "stopPod": True}` | 성공 후 워커 재활용 |
| `{}` | `{}` | `output` 키가 통째로 사라짐 (1.x). 2.x 는 `error` 나 `stopPod` 가 없으면 `{"output": {}}` |
| `"just a string"` | `{"output": "just a string"}` | 딕셔너리가 아니면 감싸짐 |

<br>

> **`error` 는 일반 필드가 아닙니다.** 반환 딕셔너리 어디에든 `error` 키가 있으면 작업이 실패합니다.
>
> ```
> DEBUG | run_job return: {'output': {'ok': False}, 'error': 'bad input'}
> ERROR | Job local_test failed with error: bad input
> ```
>
> 진짜 실패에는 보통 이게 원하는 동작입니다. 다만 `error` 를 평범한 출력 필드로 쓸 수 없다는 뜻이기도 합니다. `{"error": None}` 은 제거되고, `{"error": "경고 문구"}` 는 성공했어야 할 작업을 실패시킵니다. 다른 이름을 쓰세요.

> **`refresh_worker` 는 작업 후 워커를 재활용합니다.** GPU 메모리 누수나 라이브러리가 엉킨 상태처럼 프로세스가 망가졌을 때 유용합니다. 대신 비쌉니다. 다음 요청이 콜드 스타트를 온전히 부담합니다.

### 예외를 던지면

SDK 가 잡습니다. 워커는 살아남고 작업만 실패하며, JSON 덩어리가 반환됩니다.

```json
{"error_type": "<class 'ValueError'>",
 "error_message": "boom",
 "error_traceback": "Traceback (most recent call last): ...",
 "hostname": "...", "worker_id": "...", "runpod_version": "1.12.0"}
```

> **전체 트레이스백이 호출자에게 전달됩니다.** 절대 경로와 소스 코드 라인까지 포함해서요. 실습에서는 괜찮지만 외부에 노출되는 서비스라면 생각해볼 부분입니다. 예상 가능한 실패는 잡아서 통제된 `error` 문자열로 반환하세요.

### 제너레이터로 스트리밍

`return` 대신 `yield` 하면 각 조각이 개별 `{"output": ...}` 으로 전송됩니다. 동기·비동기 제너레이터 모두 동작합니다.

```python
def handler(job):
    for token in generate():
        yield {"token": token}

runpod.serverless.start({"handler": handler, "return_aggregate_stream": True})
```

`return_aggregate_stream: True` 를 주면 모아진 출력을 `/stream` 뿐 아니라 `/runsync` 와 `/status` 에서도 받을 수 있습니다.

> **로컬 테스트로는 검증되지 않습니다.** `test_input.json` 으로 실행하면 비스트리밍 경로를 타서 제너레이터 객체가 소비되지 않은 채 반환됩니다.
> ```
> DEBUG | run_job return: {'output': <generator object gen at 0x...>}
> ```
> 제너레이터는 실제 엔드포인트나 `--rp_serve_api` 로 테스트하세요.

### `start()` 가 받는 설정 키

| 키 | 용도 |
|---|---|
| `handler` | 필수. 동기 / 비동기 / 제너레이터 / 비동기 제너레이터 모두 가능 |
| `return_aggregate_stream` | 제너레이터 출력을 모아 `/runsync` 와 `/status` 에서 반환 |
| `concurrency_modifier` | `fn(current: int) -> int`. 워커 하나가 여러 작업을 동시에 처리 |
| `rp_args` | CLI 플래그로 채워짐. 직접 설정할 일은 거의 없음 |

`jobs_fetcher`, `jobs_handler`, `stop_signals_fetcher` 와 각 타임아웃도 존재하지만, 로컬 테스트로 실행 중이 아니면 SDK 가 덮어쓰기를 무시합니다.

### 동시성

기본적으로 워커는 한 번에 작업 하나를 처리합니다. I/O 바운드 핸들러에서는 GPU 가 놀게 됩니다.

```python
def concurrency_modifier(current: int) -> int:
    return 4

runpod.serverless.start({"handler": handler, "concurrency_modifier": concurrency_modifier})
```

스케일러가 이 함수를 호출하므로, 고정값 대신 부하나 메모리에 반응하도록 만들 수 있습니다.

### 진행 상황 보고

```python
from runpod.serverless.modules.rp_progress import progress_update

def handler(job):
    progress_update(job, "loading model")
    ...
```

호출자는 `/status` 에서 확인합니다. 백그라운드 스레드에서 실행되므로 핸들러를 막지 않습니다.

### 입력 검증

SDK 에 스키마 검증기가 들어 있어 같은 검사를 손으로 쓰지 않아도 됩니다.

```python
from runpod.serverless.utils.rp_validator import validate

SCHEMA = {
    "name": {"type": str, "required": False, "default": "World"},
    "count": {"type": int, "required": True, "constraints": lambda c: 1 <= c <= 10},
}

def handler(job):
    v = validate(job["input"], SCHEMA)
    if "errors" in v:
        return {"error": v["errors"]}
    job_input = v["validated_input"]
```

타입 확인, 기본값 적용, `constraints` 람다 검사, 예상치 못한 키 거부를 함께 수행합니다.

### 그 외 유틸리티

| import | 용도 |
|---|---|
| `runpod.serverless.utils.download_files_from_urls` | 호출자가 준 URL 을 로컬 파일로 내려받기 |
| `runpod.serverless.utils.upload_file_to_bucket` | 큰 결과물을 S3 에 올리고 URL 반환 |
| `runpod.serverless.register_fitness_check` | 기동 시 점검. 실패하면 워커가 종료되어 오케스트레이터가 재시작 |

> **반환 본문이 20MB 를 넘으면** SDK 가 S3 업로드를 권하는 팁을 남깁니다. 강제되는 제한이 아니라 로그 한 줄이지만, 제한으로 취급하는 편이 좋습니다.

### 로컬 테스트 플래그

| 플래그 | 효과 |
|---|---|
| *(없음)* | `test_input.json` 을 1회 실행하고 종료 |
| `--rp_serve_api` | `http://localhost:8000` 에 실제 엔드포인트와 같은 형태의 로컬 API 제공 |
| `--rp_api_port` / `--rp_api_host` | 바인딩 위치 변경 |
| `--rp_api_concurrency` | uvicorn 워커 수 |
| `--rp_log_level` | `ERROR`, `WARN`, `INFO`, `DEBUG` |
| `--rp_debugger` | SDK 디버거 연결 |
