# Client SDK — Code That Runs on Your Machine

[English](#english) | [한국어](#한국어)

> The half of the SDK that runs **on your own machine**, calling and managing Runpod. The other half — the worker runtime, including the handler contract — is in [worker.md](./worker.md).
>
> Read out of the installed SDK source at 1.11.0 and 1.12.0, and exercised against a live endpoint. Outputs shown are real. What 2.1.0 changes is in its own section, read from source. The base text was checked against the 2.4.0 source on 2026-11-27; what no longer holds is under *Checked against 2.4.0*.
>
> SDK 중 **내 컴퓨터에서 도는** 절반으로, Runpod 을 호출하고 관리합니다. 나머지 절반인 워커 런타임(핸들러 계약 포함)은 [worker.md](./worker.md) 에 있습니다.
>
> 1.11.0 과 1.12.0 의 설치된 SDK 소스를 읽고 실제 엔드포인트에 실행해 확인했습니다. 아래 출력은 실제 결과입니다. 2.1.0 에서 바뀐 것은 소스를 읽어 별도 섹션에 정리했습니다. 2026-11-27 에 본문을 2.4.0 소스와 다시 대조했고, 더는 맞지 않는 것은 *2.4.0 기준으로 다시 확인* 에 있습니다.

---

## English

### The SDK is two halves

| Half | You use it | Covered in |
|---|---|---|
| **Worker runtime** | Inside the container, to *be* an endpoint | [worker.md](./worker.md) |
| **Client API** | Outside, to *call and manage* Runpod | This document |

They share a package but never meet: `runpod.serverless.start()` runs in the worker, everything below runs on your machine.

### Authentication

```python
import runpod
runpod.api_key = os.environ["RUNPOD_API_KEY"]
```

Everything else fails without it. The error is explicit about the fix:

```
Expected `run_pod.api_key` to be initialized. …
An API key can be generated at https://console.runpod.io/user/settings
```

The URL in the message is stale: keys now live under [Credentials → API Keys](https://console.runpod.io/user/credentials?tab=api-keys) (console, 2026-11-07).

### Calling an endpoint

```python
ep = runpod.Endpoint("ku3jultxavac2v")
```

**`run_sync(input, timeout=86400)`** — blocks and hands back the output:

```python
ep.run_sync({"name": "SDK"}, timeout=180)
# {'greeting': 'Hello, SDK!', 'worker_id': 'rrlm8trcnfn5of'}
```

Two things it does for you:

- **It wraps your input.** `{"name": "SDK"}` becomes `{"input": {"name": "SDK"}}`. Pass `{"input": {...}}` yourself and it is left alone, so both forms work.
- **It falls back to polling.** `/runsync` does not always return a finished job — it can hand back `IN_PROGRESS`. `run_sync` notices the non-final status and polls until the job settles. Doing this over raw HTTP means writing that loop yourself.

> **The default timeout is 86,400 seconds — a full day.** A wedged job will block your script until tomorrow. Pass something realistic.

**`run(input)`** — returns immediately with a `Job`:

```python
job = ep.run({"name": "async"})
job.job_id          # '6778d623-0e9c-4214-a4c3-a18926d8d21c-e1'
job.status()        # 'IN_QUEUE'
job.output(timeout=180)
# {'greeting': 'Hello, async!', 'worker_id': 'rrlm8trcnfn5of'}
job.status()        # 'COMPLETED'
```

| Method | Behaviour |
|---|---|
| `job.status()` | Current state, cached once final |
| `job.output(timeout=0)` | `0` returns whatever is there now; above `0` polls once a second and raises `TimeoutError` |
| `job.stream()` | Generator yielding partials from a generator handler; polls once a second |
| `job.cancel()` | Cancels the job |

**`health()`** — what the endpoint is actually doing:

```python
ep.health()
{'jobs': {'completed': 7, 'failed': 5, 'inProgress': 0, 'inQueue': 0, 'retried': 5},
 'workers': {'idle': 2, 'initializing': 0, 'ready': 2, 'running': 0,
             'throttled': 0, 'unhealthy': 0}}
```

Worth checking when something looks wrong. The `failed: 5, retried: 5` above is a real record of the `{"input": {}}` requests that hung during these labs — the platform retried and failed them, which the HTTP call never told us.

**`purge_queue()`** — drops queued jobs. Useful after firing a bad batch.

### Job states

```python
FINAL_STATES = ["COMPLETED", "FAILED", "TIMED_OUT"]
is_completed(s) -> s in ["COMPLETED", "FAILED", "TIMED_OUT", "CANCELLED"]
```

> **These two disagree**: `CANCELLED` is final for `is_completed()` but not for `FINAL_STATES`. `run_sync` checks the list without it, while `job.output()` polls on the function that has it. If you cancel a job you are waiting on, prefer `output()`. This is 1.12 and 2.1; 2.4 treats `CANCELLED` as final in both and raises `JobError`.

### Async

`AsyncioEndpoint` and `AsyncioJob` cover the same ground for `asyncio`, taking an `aiohttp` session. Use them when firing many requests at once; the sync client blocks per call.

```python
async with aiohttp.ClientSession() as session:
    ep = runpod.AsyncioEndpoint("<endpoint id>", session)
    job = await ep.run({"name": "SDK"})
    print(await job.output(timeout=180))
```

They are not a drop-in swap:

| | Sync | Async |
|---|---|---|
| `run_sync` | Yes | **Absent** — use `run()` then `output()` |
| `output(timeout=0)` | Returns whatever exists now | **Raises `TimeoutError`** |

> **The async `output()` default is a trap.** It wraps the wait in `asyncio.wait_for(..., timeout)`, and `asyncio.wait_for(coro, 0)` raises `TimeoutError` even for a coroutine that returns immediately — verified. So unless the output is already cached on the object, calling `await job.output()` with no argument always raises. Always pass a timeout.

### Managing infrastructure

The same functions the console calls:

| Area | Functions |
|---|---|
| Pods | `create_pod`, `get_pods`, `get_pod`, `stop_pod`, `resume_pod`, `terminate_pod` |
| Endpoints | `create_endpoint`, `get_endpoints`, `update_endpoint_template` |
| Templates | `create_template` |
| Hardware | `get_gpus`, `get_gpu` |
| Account | `get_user`, `update_user_settings` |
| Registries | `create_container_registry_auth`, `update_…`, `delete_…` |

```python
runpod.get_gpus()          # 48 entries at time of writing
runpod.get_pods()          # everything currently costing you money
runpod.terminate_pod(pod_id)
```

`get_pods()` is the cheapest habit worth having: it surfaces Pods you forgot to stop. [`verify-auth.py`](../setup/verify-auth.py) does the same over REST v2 (`GET /v2/pods`), so it works with a scoped key that has no GraphQL access ([#103](https://github.com/litkhai/notes-on-runpod/issues/103)).

These wrap Runpod's GraphQL API, so responses come back shaped by GraphQL rather than by REST.

### What changed in 2.x

`runpod` 2.0.0 reached PyPI on 2026-10-30 and 2.1.0 on 2026-11-03. Read from the installed 2.1.0 source on 2026-11-05 and compared with 1.12.0; `get_gpus`, `get_gpu`, `get_endpoints` and `get_pods` were called read-only against a real account. Nothing was created with 2.x.

| | 1.12.0 | 2.1.0 |
|---|---|---|
| `Endpoint`, `Job`, `AsyncioEndpoint` | | Unchanged — the `runpod/endpoint/` package is identical |
| Pod, template, endpoint and GPU calls | GraphQL | REST on `https://api.runpod.io/v2` — `/v2/pods`, `/v2/templates`, `/v2/serverless`, `/v2/catalog/gpus`. `get_user` and `update_container_registry_auth` stay on GraphQL |
| A `get_gpus()` item | `id`, `displayName`, `memoryInGb` | `id`, `name`, `memory`, `price`, `maxCount`, `pool`, … |
| A `get_endpoints()` item | GraphQL fields | `gpu.pools`, `workers.min` / `max` / `idleTimeout`, `flashboot` as `"OFF"` or `"FLASHBOOT"`, `requestUrls` |
| A Pod | `desiredStatus`, `imageName`, `costPerHr`, `uptimeSeconds`, `runtime.ports[].publicPort` | `status`, `image`, `cost`, `runtime.uptime`, `runtime.ports[].public` — from the 2.1.0 CLI's own code; no Pod existed to fetch |
| `create_pod` for a CPU Pod | Sent as given | Needs `instance_id` as `<flavor>-<vCPU>-<memory>`; rejects `volume_mount_path` without a network volume, `support_public_ip`, `country_code`, `min_download` and `min_upload` before sending anything |
| `create_endpoint` | `gpu_ids` passed through to GraphQL | `-<type>` entries in `gpu_ids` become `gpu.excludedTypes` |
| The `runpod` command | The click CLI below | A new CLI, `rp`, with `runpod` as an alias: `catalog`, `endpoint`, `flash`, `pod`, `volume`, `secret`, `registry`, `logs`, `ssh`, `login`, `update`. `runpod project` and `runpod exec` are gone |
| User-Agent | `RunPod-Python-SDK/1.12.0 …` | Same format with `2.1.0`; agent detection unchanged |

<div class="warn" markdown="1">
**Code written for 1.x can fail silently on 2.x.** A Pod no longer has `desiredStatus`, so a filter such as `p.get("desiredStatus") == "RUNNING"` returns nothing — and a guard built on it stops guarding. The Pod lab stayed on `runpod~=1.12.0` for that reason until 2026-11-24, when it was ported to 2.4.0 and re-run ([#126](https://github.com/litkhai/notes-on-runpod/issues/126)).
</div>

The SDK uses the `/v2` paths on `api.runpod.io` — REST v2, [spec](https://api.runpod.io/v2/openapi.json). REST v1 at `https://rest.runpod.io/v1` was retired on 2026-11-15 and its host no longer resolves (checked 2026-11-24, [#101](https://github.com/litkhai/notes-on-runpod/issues/101)).

The upstream `CHANGELOG.md` labels the 2.0.0 notes as a second `2.1.0` section dated 2026-10-28. The GitHub release `v2.0.0` carries those notes under `2.0.0`, and PyPI and the tags agree on 2.0.0 for 2026-10-30.

### From 2.1 to 2.4

2.2.0 reached PyPI on 2026-11-09, 2.3.0 on 2026-11-17 and 2.4.0 on 2026-11-20. Read from the 2.4.0 wheel on 2026-11-25 and compared with 2.1.0 ([#134](https://github.com/litkhai/notes-on-runpod/issues/134)); the `JobError` rows were run against a stubbed client, nothing else was called.

| | 2.4.0 |
|---|---|
| A failed job | `run_sync` and `job.output()` raise `runpod.error.JobError` (`job_id`, `status`, `error`) for `FAILED`, `TIMED_OUT` and `CANCELLED`, where 2.1 returned `None`. `run_sync` on a stub answering `FAILED`: `JobError: job j1 FAILED: boom`. Code that checked for `None` now needs `try` |
| `CANCELLED` | Final for `run_sync` and `job.output()`; not for `stream()` (see *Checked against 2.4.0*) — fixed in 2.4.1, below |
| Credential profiles | `RUNPOD_PROFILE` picks a profile in `~/.runpod/config.toml`, saved with `rp login --profile NAME`; unset means `default` |
| Hosts | `RUNPOD_CONSOLE_URL` and `RUNPOD_PROXY_DOMAIN` join `RUNPOD_ENDPOINT_BASE_URL`; read on every call |
| Network volume files | New resumable upload and download through the S3-compatible API, multipart above 64 MiB, resume state under `~/.runpod/transfers` |
| User-Agent | Calls can carry `Integration/<name>`; the `runpod.apps` runtime sends `Integration/apps` |

### Checked against 2.4.0

The rest of this page was read at 1.11.0 and 1.12.0. On 2026-11-27 each claim in it was checked against the source of the 2.4.0 wheel, the current release ([#166](https://github.com/litkhai/notes-on-runpod/issues/166)). These no longer hold, or never did; the rest still does. Read from source only — nothing in this table was run.

| Claim in the text | 2.4.0 |
|---|---|
| `CANCELLED` is final in 2.4 | For `run_sync` and `job.output()`. `job.stream()` and the async `stream()` still stop only on `COMPLETED`, `FAILED` and `TIMED_OUT`, so on a cancelled job they keep polling — fixed in 2.4.1, below |
| `RUNPOD_API_BASE_URL` points the GraphQL control plane | It is also the base of every REST v2 call: Pods, templates, Serverless, catalog, registries |
| Infrastructure functions | Same names. `resume_pod(..., gpu_count=…)` raises `ValueError`; `stop_pod` and `terminate_pod` take no `api_key`; `update_user_settings` and registry-credential create and delete call REST v2. REST calls retry on 429: three retries, at most 60 s of waiting, 30 s timeout |
| `get_pods()` lists everything that bills | One `GET /v2/pods`: the first page only |
| Every client call carries a User-Agent | Only control-plane calls. `Endpoint`, `Job` and `AsyncioEndpoint` send the HTTP library's default; 1.12 did the same |
| Worker traffic is not tagged | It is: the worker's HTTP session sends the SDK User-Agent with the agent suffix; 1.12 did the same |
| Input is wrapped in `{"input": …}` unless it already is | `{"input": {}}` is wrapped again, and `AsyncioEndpoint.run` always wraps; 1.12 did the same — fixed in 2.4.1, below |
| Hosts are read on every call | `Endpoint` and `Job` read `RUNPOD_ENDPOINT_BASE_URL` once, at `import runpod` |
| The CLI drops `project` and `exec` | `config` is gone too |

### From 2.4.0 to 2.4.1

2.4.1 reached PyPI on 2026-12-01. Read from the 2.4.1 wheel on 2026-12-07 and compared with 2.4.0 ([#172](https://github.com/litkhai/notes-on-runpod/issues/172)); source only then, run on 2026-12-10 (below). `api/`, the User-Agent code and the host settings did not change.

| | 2.4.1 |
|---|---|
| `CANCELLED` | Final everywhere: `stream()` on both clients now stops on it, and no longer fails on a final response without a `stream` key |
| Input wrapping | Wrapped only when there is no `input` key, in `run`, `run_sync` and `AsyncioEndpoint.run`; `{"input": {}}` is sent as is. A falsy value such as `{"input": None}` is no longer wrapped either |
| `run_sync(timeout=…)` | One wall-clock budget for the POST and the polling together; a result that lands after it raises `TimeoutError` |
| `job.output(timeout>0)` | Counts elapsed time, with each status request capped at 10 s. The async `output()` with the default `0` now returns what is there, as the sync one does, instead of raising |
| Retries | The client's retry adapter (5 tries, back-off 1, on 408 and 429) is now mounted on `https://` as well; in 2.4.0 it was on `http://` only, so production calls never retried |
| CLI SSH | `rp ssh` pins Pod host keys in `~/.runpod/known_hosts` and rejects a changed key, instead of accepting any |

**Run on 2026-12-10** ([#196](https://github.com/litkhai/notes-on-runpod/issues/196)): the same calls from the 2.4.0 and the 2.4.1 client, against CPU endpoints running the lab 06 probe worker on 2.4.1. Results in `sdk/results/client_2.4.0_vs_2.4.1.json`.

| Call | 2.4.0 | 2.4.1 |
|---|---|---|
| Retries on `https://` | none (`max_retries` 0) | 5, as on `http://` |
| `job.stream()` on a job cancelled 6 s after submit | still polling after 75 s | returned at once, no chunks |
| `job.output(timeout=4)` on a 20 s job | `TimeoutError` after 5.6 s | `TimeoutError` after 4.5 s |
| `run_sync(…, timeout=5)` on a 20 s job | `requests` `ReadTimeout` after 5.0 s | the same, not `TimeoutError` |
| `{"input": {…}}` passed in | sent as is | sent as is |

- **`run_sync` still raises `requests.exceptions.ReadTimeout`** when the job outlasts the timeout: the POST to `/runsync` waits for the result, so the HTTP read times out before the polling budget does. Catch both.
- Not exercised: `{"input": {}}` with an empty dict (the probe cannot tell it from `{}`), and `AsyncioEndpoint`. The cancelled job had produced no chunk yet when it was cancelled.

### From 2.4.1 to 2.5.0

2.5.0 reached PyPI on 2026-12-11. It needs Python 3.11 or newer and adds CLI commands; `endpoint/runner.py` differs from 2.4.1 only in type annotations. Run on 2026-12-14 ([#198](https://github.com/litkhai/notes-on-runpod/issues/198)); results in `sdk/results/client_2.5.0.json`.

| | 2.5.0 |
|---|---|
| Client calls of 2026-12-10 | Same results as 2.4.1: retries on `https://`, `stream()` ends on `CANCELLED`, `{"input": …}` sent as is, `run_sync(timeout=5)` raises `requests` `ReadTimeout` |
| `job.output(timeout=4)` on a 20 s job | `ConnectionError` after about 35 s, six times out of six, **with 2.4.1 too** on the same day; 2.4.1 raised `TimeoutError` after 4.5 s on 2026-12-10. Not a 2.5.0 change; the cause is below |
| `rp template list` | Works with a key without GraphQL |
| `rp datacenter list`, `rp account` | `Unauthorized` with a key without GraphQL: both call GraphQL (`run_graphql_query` in `rp_cli/datacenter.py` and `rp_cli/user.py`) |

**Why `job.output(timeout)` can take about 35 s** ([#207](https://github.com/litkhai/notes-on-runpod/issues/207)). When a status poll starts with less of the budget left than the server takes to answer, the request timeout is that small remainder and the read times out. The client's retry adapter, `Retry(total=5, backoff_factor=1)`, retries a GET on a read timeout: five more tries with the same short timeout, after back-offs of 0, 2, 4, 8 and 16 s. Then `requests` raises `ConnectionError` (from `MaxRetryError` → `ReadTimeoutError`), not `TimeoutError`, about 30 s past the budget. It depends on where the last poll falls against the deadline, so the same call gave `TimeoutError` at 4.5 s on 2026-12-10.

Reproduced 2026-12-14 with no account: `sdk/repro/output_timeout_retry.py` against a local `/status` server, with `runner.py` and `helpers.py` from tags v2.4.1 and v2.5.0, `requests` 2.34.2, `urllib3` 2.8.0. With answers taking 0.3 s, both versions raised that `ConnectionError` after 34.4 s, six status requests in the last poll; with 0.02 s and 0.6 s both raised `TimeoutError` at 4.0 s. Results in `sdk/results/output_timeout_retry.json`. Reported upstream as [runpod/runpod-python#825](https://github.com/runpod/runpod-python/issues/825) on 2026-12-15. Re-run on a real endpoint 2026-12-15 ([#216](https://github.com/litkhai/notes-on-runpod/issues/216)): `sdk/repro/output_timeout_real.py` on a temporary CPU endpoint (`cpu3c`, 2 vCPU, deleted afterwards) with one job running, status round trip 0.29–0.65 s from the client, Python 3.15.2, `urllib3` 2.8.1, `output(timeout=T)` for T from 3.0 to 4.3 s. 2.4.1 raised `ConnectionError` after 34.5–35.3 s at T 4.00–4.15; 2.5.0 after 34.7–35.4 s at T 4.05–4.20 and 4.30. In each case the last poll went out with 0.07–0.21 s left, less than the round trip, and was sent six times. Every other T raised `TimeoutError` within 0.34 s of the budget. Results in `sdk/results/output_timeout_real_T*.json`. Catch `requests.exceptions.ConnectionError` as well as `TimeoutError`, and allow about 30 s past the budget.

The labs keep `runpod~=2.4.0`, which does not select 2.5.0.

### REST v1 to v2

The labs that call the REST API directly moved to REST v2 on 2026-11-24 ([#101](https://github.com/litkhai/notes-on-runpod/issues/101)). REST v1 at `rest.runpod.io` was retired on 2026-11-15; its host no longer resolves. Field names below are from the [v2 spec](https://api.runpod.io/v2/openapi.json) (75 paths, read 2026-11-24).

| What | REST v1 | REST v2 |
|---|---|---|
| Base | `https://rest.runpod.io/v1` | `https://api.runpod.io/v2` |
| Serverless | `/endpoints` | `/serverless` |
| Network volumes | `/networkvolumes`, `dataCenterId` | `/network-volumes`, `dataCenter` |
| Start, stop, restart | `POST /pods/{id}/start` … | `POST /pods/{id}/action` with `{"action": …}` |
| Lists | a JSON array | `{"pods": […], "pagination": …}`, up to 1000 per page |
| Pod compute | `gpuTypeIds` list, `gpuCount`, `cpuFlavorIds`, `vcpuCount` | `gpu: {id, count}` — one type — or `cpu: {id, vcpuCount}` |
| Pod disks | `containerDiskInGb`, `volumeInGb`, `networkVolumeId` | `disk`, `mounts.persistent`, `mounts.network[]`; `persistent` is refused on CPU Pods and together with `network` |
| SSH | always set up | only with `startSsh: true`; the Pod returns `ssh.direct.command` |
| Serverless GPUs | `gpuTypeIds`, tried in order | `gpu.pools` (e.g. `ADA_24`) plus `gpu.excludedTypes`, no order |
| Serverless workers | `workersMin`, `workersMax`, `idleTimeout` | `workers: {min, max, idleTimeout}`; `type` and `scaling` are required |
| FlashBoot | `true` / `false` | `OFF`, `FLASHBOOT`, `PRIORITY_FLASHBOOT`; default `OFF` |
| Endpoint billing | `/billing/endpoints?endpointId=` | `/billing/serverless?serverlessId=` |

**Verified, free reads only:** every list and `GET /serverless/{id}`, `GET /billing/serverless`, the GPU and CPU catalogs, and `status` in `pod/02`–`04` plus `deploy.py --dry-run` in `serverless/03`, with a read-only scoped key. A write with that key came back `403 this API key does not grant tags:write`. Creates, starts and deletes were not re-run, so each lab's "Verified" line still names the v1 run.

**Compared with the Runpod plugin.** The Runpod Claude Code plugin 2.2.1 ships `/runpod:migrate`. The `claude` CLI on this machine was not logged in, so a separate agent followed the plugin's `runpod-migrate` skill on a clean worktree, with no API access. The two migrations agreed on paths, bodies, the list envelope and `startSsh`.

- **The plugin found more call sites.** `flashboot_alternate.py` and `stock_create_probe.py` reuse another script's API helper and were missed by hand; `active.py` now resends `workers.max` and `idleTimeout` with `min`. Both changes were taken from its run.
- **Its scanner missed two f-string paths** (`/pods/{id}/{action}`); both migrations found them by reading the code.
- **It kept two scripts on v1** where v2 lacks a field (`supportPublicIp`, machine id). That cannot run any more; here they moved to v2 and record what v2 lacks.
- **It resolves pools at run time** from the catalog, with exclusions that keep the exact v1 GPU set; here the pools are fixed from one catalog read, which admits the other cards in each pool.
- **It set `timeout: 600000` from memory**; here `timeout` is left at the spec default (300000 ms).
- **It edited no prose** — its scanner leaves Markdown out. The docs were changed by hand.

### Pointing the SDK somewhere else

Both base URLs are environment variables, which is how you aim the client at a mock or a proxy without touching code:

| Variable | Default | Used by |
|---|---|---|
| `RUNPOD_ENDPOINT_BASE_URL` | `https://api.runpod.ai/v2` | `Endpoint` / `Job` |
| `RUNPOD_API_BASE_URL` | `https://api.runpod.io` | the GraphQL control plane |

`RUNPOD_UA_INTEGRATION` appends `Integration/<value>` to the User-Agent. Set it when the SDK is embedded in something and you want that attributed separately from the agent detection below.

### The SDK reports which AI agent is driving it

Every client call carries a User-Agent, and the SDK inspects the environment to work out whether a coding agent is at the keyboard. Run from this repository, under Claude Code:

```python
>>> from runpod import agent, user_agent
>>> agent.detect()
'claude-code'
>>> user_agent.USER_AGENT
'RunPod-Python-SDK/1.12.0 (Darwin 25.6.0; arm64) Language/Python 3.11.14 (via claude-code)'
```

The trigger was `CLAUDECODE=1`. The registry covers 21 harnesses — Claude Code, Codex, Cursor, Gemini CLI, Copilot, Cline, Zed, Replit and more — and deliberately mirrors [Hugging Face's public agent-harnesses list](https://github.com/huggingface/huggingface.js/blob/main/packages/tasks/src/agent-harnesses.ts) so the same identifiers are used across tools. Any tool can also self-identify by setting `AI_AGENT`; the value is sanitised to `[A-Za-z0-9._-]` and capped at 64 characters so it cannot forge a header.

Two details worth noticing. Order matters in the registry — `cowork` is checked before `claude-code`, and `cursor-cli` before `cursor`, because the broader signal can co-occur with the narrower one. And a bare `AGENT` variable is deliberately *not* honoured: it is too common in CI runners and shell setups, and would attribute traffic to noise.

> **This is client-side only.** The worker's own HTTP path (`serverless/modules/rp_http.py`) does not use it, so traffic from inside a running worker is not tagged. It is the calls you make from your machine that are attributed.

"An AI agent made this API call" is therefore a fact Runpod collects.

### The bundled `runpod` CLI

Installing the SDK also installs a `runpod` command. **This is not `runpodctl`** — that is a separate Go binary from a Homebrew tap. Both exist, and they are not the same tool.

```
runpod config    # store your API key
runpod pod       # create / list / connect / sync
runpod exec      # run commands on a pod
runpod ssh       # manage SSH keys
runpod project   # new / start / deploy
```

`runpod project` is the least advertised part of the SDK and the most different from everything else here. It does not build images at all — it syncs your working directory onto a live Pod.

| Command | What it does |
|---|---|
| `new` | Scaffolds a project. Starter templates: `default`, `llama2` |
| `start` | Brings up a dev Pod from `runpod.toml`, rsyncs the current directory to it, creates a venv there, installs `requirements.txt`, then watches for changes and re-syncs |
| `deploy` | Ships the result as an endpoint |

`runpod.toml` carries two tables:

```toml
[project]
name, uuid, gpu, gpu_count, base_image,
container_disk_size_gb, volume_mount_path, ports, env_vars,
storage_id          # a network volume, so the dev environment survives

[runtime]
handler_path, python_version, requirements_path
```

`.runpodignore` controls what gets synced, on top of the built-in exclusions `__pycache__/`, `*.pyc`, `.*.swp`, `.git/`, `*.tmp`, `*.log`.

The trade against the image-build cycle these labs teach: edits land on the Pod in seconds rather than minutes, but a Pod bills the whole time it is up, and what you end up deploying is not the artefact you were editing.

In 2.x the `runpod` command is the new `rp` CLI instead — see the table above.

### Gotchas worth remembering

| Thing | Why it matters |
|---|---|
| `run_sync` default timeout is 24h | A hung job blocks your script all day |
| `run_sync` auto-wraps input | Both `{"x": 1}` and `{"input": {"x": 1}}` work; helpful, but obscures the wire format |
| `/runsync` may return `IN_PROGRESS` | The SDK polls for you; raw HTTP callers must handle it |
| `CANCELLED` is inconsistent between the two state checks | Prefer `job.output()` when cancellation is possible; on 2.4 both raise `JobError` |
| `job.output()` and `stream()` poll every second | Fine for labs; a tight loop for latency-sensitive work |
| The `runpod` CLI ≠ `runpodctl` | Different tools, overlapping names |

---

## 한국어

### SDK 는 두 부분입니다

| 구분 | 사용하는 위치 | 문서 |
|---|---|---|
| **워커 런타임** | 컨테이너 안에서, 엔드포인트가 *되기* 위해 | [worker.md](./worker.md) |
| **클라이언트 API** | 바깥에서, Runpod 을 *호출하고 관리*하기 위해 | 이 문서 |

같은 패키지에 있지만 서로 만나지 않습니다. `runpod.serverless.start()` 는 워커에서 돌고, 아래 내용은 내 컴퓨터에서 돕니다.

### 인증

```python
import runpod
runpod.api_key = os.environ["RUNPOD_API_KEY"]
```

이게 없으면 나머지가 전부 실패합니다. 오류 메시지가 해결 방법까지 알려줍니다.

```
Expected `run_pod.api_key` to be initialized. …
An API key can be generated at https://console.runpod.io/user/settings
```

메시지 속 URL 은 낡았습니다. 키는 이제 [Credentials → API Keys](https://console.runpod.io/user/credentials?tab=api-keys) 에 있습니다 (콘솔, 2026-11-07).

### 엔드포인트 호출

```python
ep = runpod.Endpoint("ku3jultxavac2v")
```

**`run_sync(input, timeout=86400)`** — 완료까지 대기하고 출력을 돌려줍니다.

```python
ep.run_sync({"name": "SDK"}, timeout=180)
# {'greeting': 'Hello, SDK!', 'worker_id': 'rrlm8trcnfn5of'}
```

대신 처리해 주는 것이 두 가지 있습니다.

- **입력을 자동으로 감쌉니다.** `{"name": "SDK"}` 가 `{"input": {"name": "SDK"}}` 로 바뀝니다. 직접 `{"input": {...}}` 를 넘기면 그대로 두므로 두 형태 모두 동작합니다.
- **폴링으로 자동 전환합니다.** `/runsync` 가 항상 완료된 작업을 돌려주지는 않습니다. `IN_PROGRESS` 가 올 수 있는데, `run_sync` 는 이를 알아채고 작업이 끝날 때까지 폴링합니다. 순수 HTTP 로 호출하면 이 루프를 직접 작성해야 합니다.

> **기본 타임아웃이 86,400초, 즉 하루입니다.** 멈춘 작업 하나가 스크립트를 내일까지 붙잡습니다. 현실적인 값을 넘기세요.

**`run(input)`** — 즉시 `Job` 을 반환합니다.

```python
job = ep.run({"name": "async"})
job.job_id          # '6778d623-0e9c-4214-a4c3-a18926d8d21c-e1'
job.status()        # 'IN_QUEUE'
job.output(timeout=180)
# {'greeting': 'Hello, async!', 'worker_id': 'rrlm8trcnfn5of'}
job.status()        # 'COMPLETED'
```

| 메서드 | 동작 |
|---|---|
| `job.status()` | 현재 상태. 최종 상태가 되면 캐시됨 |
| `job.output(timeout=0)` | `0` 이면 현재 값을 즉시 반환, `0` 초과면 1초 간격 폴링 후 `TimeoutError` |
| `job.stream()` | 제너레이터 핸들러의 조각을 순차 반환. 1초 간격 폴링 |
| `job.cancel()` | 작업 취소 |

**`health()`** — 엔드포인트가 실제로 무엇을 하고 있는지 보여줍니다.

```python
ep.health()
{'jobs': {'completed': 7, 'failed': 5, 'inProgress': 0, 'inQueue': 0, 'retried': 5},
 'workers': {'idle': 2, 'initializing': 0, 'ready': 2, 'running': 0,
             'throttled': 0, 'unhealthy': 0}}
```

뭔가 이상할 때 확인할 가치가 있습니다. 위의 `failed: 5, retried: 5` 는 이 실습 중 멈췄던 `{"input": {}}` 요청들의 실제 기록입니다. 플랫폼이 재시도하고 실패시켰는데, HTTP 호출만으로는 알 수 없던 사실입니다.

**`purge_queue()`** — 대기 중인 작업을 비웁니다. 잘못된 배치를 던진 뒤에 유용합니다.

### 작업 상태

```python
FINAL_STATES = ["COMPLETED", "FAILED", "TIMED_OUT"]
is_completed(s) -> s in ["COMPLETED", "FAILED", "TIMED_OUT", "CANCELLED"]
```

> **이 둘이 서로 다릅니다.** `CANCELLED` 는 `is_completed()` 에서는 최종 상태지만 `FINAL_STATES` 에는 없습니다. `run_sync` 는 `CANCELLED` 가 빠진 목록을 확인하고, `job.output()` 은 포함된 함수로 폴링합니다. 대기 중인 작업을 취소할 가능성이 있다면 `output()` 쪽이 안전합니다. 1.12 와 2.1 의 이야기이고, 2.4 는 두 곳 모두 `CANCELLED` 를 최종 상태로 보고 `JobError` 를 던집니다.

### 비동기

`AsyncioEndpoint` 와 `AsyncioJob` 이 같은 영역을 `asyncio` 용으로 제공하며 `aiohttp` 세션을 받습니다. 요청을 많이 동시에 던질 때 사용하세요. 동기 클라이언트는 호출마다 블로킹합니다.

```python
async with aiohttp.ClientSession() as session:
    ep = runpod.AsyncioEndpoint("<엔드포인트 id>", session)
    job = await ep.run({"name": "SDK"})
    print(await job.output(timeout=180))
```

그대로 바꿔 끼울 수는 없습니다.

| | 동기 | 비동기 |
|---|---|---|
| `run_sync` | 있음 | **없음** — `run()` 후 `output()` |
| `output(timeout=0)` | 현재 있는 값을 반환 | **`TimeoutError` 발생** |

> **비동기 `output()` 의 기본값이 함정입니다.** 내부에서 `asyncio.wait_for(..., timeout)` 로 감싸는데, `asyncio.wait_for(coro, 0)` 은 즉시 반환하는 코루틴에도 `TimeoutError` 를 냅니다 — 직접 확인했습니다. 따라서 객체에 결과가 이미 캐시돼 있지 않은 한, 인자 없이 `await job.output()` 을 호출하면 항상 예외가 납니다. 타임아웃을 반드시 넘기세요.

### 인프라 관리

콘솔이 호출하는 것과 같은 함수들입니다.

| 영역 | 함수 |
|---|---|
| Pod | `create_pod`, `get_pods`, `get_pod`, `stop_pod`, `resume_pod`, `terminate_pod` |
| 엔드포인트 | `create_endpoint`, `get_endpoints`, `update_endpoint_template` |
| 템플릿 | `create_template` |
| 하드웨어 | `get_gpus`, `get_gpu` |
| 계정 | `get_user`, `update_user_settings` |
| 레지스트리 | `create_container_registry_auth`, `update_…`, `delete_…` |

```python
runpod.get_gpus()          # 작성 시점 기준 48개
runpod.get_pods()          # 지금 비용이 나가고 있는 모든 것
runpod.terminate_pod(pod_id)
```

`get_pods()` 는 습관으로 삼을 만합니다. 끄는 것을 잊은 Pod 를 드러내 주기 때문입니다. [`verify-auth.py`](../setup/verify-auth.py) 는 같은 일을 REST v2 (`GET /v2/pods`) 로 하므로 GraphQL 권한이 없는 scoped 키로도 동작합니다 ([#103](https://github.com/litkhai/notes-on-runpod/issues/103)).

이들은 Runpod 의 GraphQL API 를 감싼 것이라, 응답이 REST 가 아니라 GraphQL 형태로 돌아옵니다.

### 2.x 에서 바뀐 것

`runpod` 2.0.0 은 2026-10-30, 2.1.0 은 2026-11-03 에 PyPI 에 올라왔습니다. 2026-11-05 에 설치된 2.1.0 소스를 읽고 1.12.0 과 비교했으며, `get_gpus`, `get_gpu`, `get_endpoints`, `get_pods` 는 실제 계정에 읽기 전용으로 호출했습니다. 2.x 로 생성한 것은 없습니다.

| | 1.12.0 | 2.1.0 |
|---|---|---|
| `Endpoint`, `Job`, `AsyncioEndpoint` | | 그대로 — `runpod/endpoint/` 패키지가 동일 |
| Pod, 템플릿, 엔드포인트, GPU 호출 | GraphQL | `https://api.runpod.io/v2` 의 REST — `/v2/pods`, `/v2/templates`, `/v2/serverless`, `/v2/catalog/gpus`. `get_user` 와 `update_container_registry_auth` 는 GraphQL 그대로 |
| `get_gpus()` 항목 | `id`, `displayName`, `memoryInGb` | `id`, `name`, `memory`, `price`, `maxCount`, `pool`, … |
| `get_endpoints()` 항목 | GraphQL 필드 | `gpu.pools`, `workers.min` / `max` / `idleTimeout`, `"OFF"` 또는 `"FLASHBOOT"` 인 `flashboot`, `requestUrls` |
| Pod | `desiredStatus`, `imageName`, `costPerHr`, `uptimeSeconds`, `runtime.ports[].publicPort` | `status`, `image`, `cost`, `runtime.uptime`, `runtime.ports[].public` — 2.1.0 CLI 자체 코드 기준. 조회할 Pod 이 없었음 |
| CPU Pod 의 `create_pod` | 주어진 대로 전송 | `<flavor>-<vCPU>-<메모리>` 형식의 `instance_id` 필수. 네트워크 볼륨 없는 `volume_mount_path`, `support_public_ip`, `country_code`, `min_download`, `min_upload` 는 전송 전에 거부 |
| `create_endpoint` | `gpu_ids` 를 GraphQL 에 그대로 전달 | `gpu_ids` 의 `-<type>` 항목이 `gpu.excludedTypes` 가 됨 |
| `runpod` 명령 | 아래의 click CLI | 새 CLI `rp`, `runpod` 은 별칭: `catalog`, `endpoint`, `flash`, `pod`, `volume`, `secret`, `registry`, `logs`, `ssh`, `login`, `update`. `runpod project` 와 `runpod exec` 는 사라짐 |
| User-Agent | `RunPod-Python-SDK/1.12.0 …` | 같은 형식에 `2.1.0`. 에이전트 감지는 그대로 |

<div class="warn" markdown="1">
**1.x 용 코드가 2.x 에서 조용히 틀릴 수 있습니다.** Pod 에 더는 `desiredStatus` 가 없으므로 `p.get("desiredStatus") == "RUNNING"` 같은 필터는 아무것도 돌려주지 않고, 그 위에 세운 안전장치는 작동을 멈춥니다. 그래서 Pod 실습은 2026-11-24 까지 `runpod~=1.12.0` 에 머물렀고, 이후 2.4.0 으로 포팅해 다시 실행했습니다 ([#126](https://github.com/litkhai/notes-on-runpod/issues/126)).
</div>

SDK 는 `api.runpod.io` 의 `/v2` 경로, 즉 REST v2 를 씁니다 ([스펙](https://api.runpod.io/v2/openapi.json)). `https://rest.runpod.io/v1` 의 REST v1 은 2026-11-15 에 폐기됐고 호스트가 더는 조회되지 않습니다 (2026-11-24 확인, [#101](https://github.com/litkhai/notes-on-runpod/issues/101)).

상류 `CHANGELOG.md` 는 2.0.0 의 노트를 2026-10-28 날짜의 두 번째 `2.1.0` 섹션으로 표기합니다. GitHub 릴리스 `v2.0.0` 에는 같은 노트가 `2.0.0` 으로 올라 있고, PyPI 와 태그도 2026-10-30 의 2.0.0 으로 일치합니다.

### 2.1 에서 2.4 로

2.2.0 은 2026-11-09, 2.3.0 은 2026-11-17, 2.4.0 은 2026-11-20 에 PyPI 에 올라왔습니다. 2026-11-25 에 2.4.0 휠을 읽고 2.1.0 과 비교했습니다 ([#134](https://github.com/litkhai/notes-on-runpod/issues/134)). `JobError` 두 행은 가짜 클라이언트로 실행해 확인했고, 그 밖에는 호출하지 않았습니다.

| | 2.4.0 |
|---|---|
| 실패한 작업 | `run_sync` 와 `job.output()` 이 `FAILED`, `TIMED_OUT`, `CANCELLED` 에서 `runpod.error.JobError` (`job_id`, `status`, `error`) 를 던집니다. 2.1 은 `None` 을 돌려줬습니다. `FAILED` 를 돌려주는 가짜 클라이언트에서 `run_sync` 는 `JobError: job j1 FAILED: boom`. `None` 을 확인하던 코드는 이제 `try` 가 필요합니다 |
| `CANCELLED` | `run_sync` 와 `job.output()` 은 최종 상태로 봅니다. `stream()` 은 아닙니다 (*2.4.0 기준으로 다시 확인* 참고) — 2.4.1 에서 고쳐짐 (아래) |
| 인증 프로필 | `RUNPOD_PROFILE` 이 `~/.runpod/config.toml` 의 프로필을 고릅니다 (`rp login --profile NAME` 으로 저장). 비어 있으면 `default` |
| 호스트 | `RUNPOD_ENDPOINT_BASE_URL` 에 `RUNPOD_CONSOLE_URL`, `RUNPOD_PROXY_DOMAIN` 이 더해졌고, 호출할 때마다 읽습니다 |
| 네트워크 볼륨 파일 | S3 호환 API 를 통한 이어받기 가능한 업로드·다운로드가 새로 생겼습니다. 64 MiB 초과는 multipart, 재개 상태는 `~/.runpod/transfers` |
| User-Agent | 호출에 `Integration/<name>` 을 붙일 수 있고, `runpod.apps` 런타임은 `Integration/apps` 를 보냅니다 |

### 2.4.0 기준으로 다시 확인

이 문서의 나머지는 1.11.0 과 1.12.0 에서 읽었습니다. 2026-11-27 에 그 내용을 현재 릴리스인 2.4.0 휠의 소스와 하나씩 대조했습니다 ([#166](https://github.com/litkhai/notes-on-runpod/issues/166)). 아래는 더는 맞지 않거나 처음부터 틀렸던 것이고, 나머지는 그대로 맞습니다. 소스만 읽었으며 이 표의 내용은 실행하지 않았습니다.

| 본문의 주장 | 2.4.0 |
|---|---|
| 2.4 에서 `CANCELLED` 는 최종 상태 | `run_sync` 와 `job.output()` 에서만. `job.stream()` 과 비동기 `stream()` 은 여전히 `COMPLETED` · `FAILED` · `TIMED_OUT` 에서만 멈추므로, 취소된 작업에서는 계속 폴링합니다 — 2.4.1 에서 고쳐짐 (아래) |
| `RUNPOD_API_BASE_URL` 은 GraphQL 컨트롤 플레인 주소 | 모든 REST v2 호출의 기준 주소이기도 합니다: Pod, 템플릿, Serverless, 카탈로그, 레지스트리 |
| 인프라 함수 | 이름은 같습니다. `resume_pod(..., gpu_count=…)` 는 `ValueError` 를 냅니다. `stop_pod` · `terminate_pod` 는 `api_key` 를 받지 않습니다. `update_user_settings` 와 레지스트리 자격 증명 생성·삭제는 REST v2 를 부릅니다. REST 호출은 429 에서 재시도합니다: 3회, 대기 최대 60초, 타임아웃 30초 |
| `get_pods()` 는 과금되는 것을 모두 보여줌 | `GET /v2/pods` 한 번, 첫 페이지만 |
| 모든 클라이언트 호출에 User-Agent 가 붙음 | 컨트롤 플레인 호출만. `Endpoint` · `Job` · `AsyncioEndpoint` 는 HTTP 라이브러리 기본값을 보냅니다. 1.12 도 같았습니다 |
| 워커 트래픽에는 표시가 없음 | 있습니다. 워커의 HTTP 세션이 에이전트 접미사가 붙은 SDK User-Agent 를 보냅니다. 1.12 도 같았습니다 |
| 입력이 이미 `{"input": …}` 이 아니면 감쌈 | `{"input": {}}` 은 한 번 더 감싸고, `AsyncioEndpoint.run` 은 항상 감쌉니다. 1.12 도 같았습니다 — 2.4.1 에서 고쳐짐 (아래) |
| 호스트는 호출마다 읽음 | `Endpoint` 와 `Job` 은 `RUNPOD_ENDPOINT_BASE_URL` 을 `import runpod` 때 한 번 읽습니다 |
| CLI 에서 `project` 와 `exec` 가 빠짐 | `config` 도 빠졌습니다 |

### 2.4.0 에서 2.4.1 로

2.4.1 은 2026-12-01 에 PyPI 에 올라왔습니다. 2026-12-07 에 2.4.1 휠을 읽고 2.4.0 과 비교했습니다 ([#172](https://github.com/litkhai/notes-on-runpod/issues/172)). 그때는 소스만 읽었고, 2026-12-10 에 실행했습니다 (아래). `api/`, User-Agent 코드, 호스트 설정은 바뀌지 않았습니다.

| | 2.4.1 |
|---|---|
| `CANCELLED` | 어디서나 최종 상태. 두 클라이언트의 `stream()` 이 여기서 멈추고, `stream` 키가 없는 최종 응답에서도 실패하지 않습니다 |
| 입력 감싸기 | `run`, `run_sync`, `AsyncioEndpoint.run` 모두 `input` 키가 없을 때만 감쌉니다. `{"input": {}}` 은 그대로 보냅니다. `{"input": None}` 같은 falsy 값도 더는 감싸지 않습니다 |
| `run_sync(timeout=…)` | POST 와 폴링을 합친 하나의 벽시계 시간 예산. 그 뒤에 도착한 결과는 `TimeoutError` 를 냅니다 |
| `job.output(timeout>0)` | 경과 시간을 세며, 상태 요청 하나는 최대 10초. 비동기 `output()` 은 기본값 `0` 에서 예외 대신 동기판처럼 지금 있는 결과를 돌려줍니다 |
| 재시도 | 클라이언트의 재시도 어댑터 (5회, back-off 1, 408·429) 가 이제 `https://` 에도 붙습니다. 2.4.0 에서는 `http://` 에만 있어 실제 호출은 재시도하지 않았습니다 |
| CLI SSH | `rp ssh` 가 Pod 호스트 키를 `~/.runpod/known_hosts` 에 고정하고, 바뀐 키는 거부합니다. 전에는 아무 키나 받았습니다 |

**2026-12-10 실행** ([#196](https://github.com/litkhai/notes-on-runpod/issues/196)): 2.4.0 과 2.4.1 클라이언트로 같은 호출을 했습니다. 엔드포인트는 실습 06 프로브 워커를 2.4.1 로 돌리는 CPU 엔드포인트입니다. 결과는 `sdk/results/client_2.4.0_vs_2.4.1.json`.

| 호출 | 2.4.0 | 2.4.1 |
|---|---|---|
| `https://` 재시도 | 없음 (`max_retries` 0) | 5회, `http://` 와 같음 |
| 제출 6초 뒤 취소한 작업에 `job.stream()` | 75초 뒤에도 계속 폴링 | 바로 끝남, 청크 없음 |
| 20초 작업에 `job.output(timeout=4)` | 5.6초 뒤 `TimeoutError` | 4.5초 뒤 `TimeoutError` |
| 20초 작업에 `run_sync(…, timeout=5)` | 5.0초 뒤 `requests` `ReadTimeout` | 같음, `TimeoutError` 아님 |
| `{"input": {…}}` 를 넘김 | 그대로 보냄 | 그대로 보냄 |

- **`run_sync` 는 작업이 제한 시간을 넘기면 여전히 `requests.exceptions.ReadTimeout` 을 냅니다.** `/runsync` POST 가 결과를 기다리므로 폴링 예산보다 HTTP 읽기 제한이 먼저 끝납니다. 둘 다 잡으세요.
- 확인하지 못한 것: 빈 dict 의 `{"input": {}}` (프로브가 `{}` 와 구별하지 못함), `AsyncioEndpoint`. 취소한 작업은 취소될 때까지 청크를 하나도 만들지 않았습니다.

### 2.4.1 에서 2.5.0 으로

2.5.0 은 2026-12-11 에 PyPI 에 올라왔습니다. Python 3.11 이상이 필요하고 CLI 명령이 늘었습니다. `endpoint/runner.py` 는 2.4.1 과 타입 표기만 다릅니다. 2026-12-14 에 실행했습니다 ([#198](https://github.com/litkhai/notes-on-runpod/issues/198)). 결과는 `sdk/results/client_2.5.0.json`.

| | 2.5.0 |
|---|---|
| 2026-12-10 의 클라이언트 호출 | 2.4.1 과 같음: `https://` 재시도, `CANCELLED` 에서 `stream()` 종료, `{"input": …}` 그대로 보냄, `run_sync(timeout=5)` 는 `requests` `ReadTimeout` |
| 20초 작업에 `job.output(timeout=4)` | 약 35초 뒤 `ConnectionError`, 여섯 번 모두. **같은 날 2.4.1 도 같았습니다.** 2026-12-10 에는 2.4.1 이 4.5초에 `TimeoutError`. 2.5.0 의 변화가 아니며 원인은 아래에 |
| `rp template list` | GraphQL 권한 없는 키로 동작 |
| `rp datacenter list`, `rp account` | GraphQL 권한 없는 키로는 `Unauthorized`: 둘 다 GraphQL 을 부릅니다 (`rp_cli/datacenter.py`, `rp_cli/user.py` 의 `run_graphql_query`) |

**`job.output(timeout)` 이 약 35초 걸리는 이유** ([#207](https://github.com/litkhai/notes-on-runpod/issues/207)). 상태 폴링이 서버 응답 시간보다 적은 예산을 남기고 시작되면, 요청 타임아웃이 그 작은 나머지가 되어 읽기가 시간 초과됩니다. 클라이언트의 재시도 어댑터 `Retry(total=5, backoff_factor=1)` 는 GET 의 읽기 시간 초과를 재시도합니다. 같은 짧은 타임아웃으로 다섯 번 더, 0, 2, 4, 8, 16초씩 기다린 뒤입니다. 그다음 `requests` 가 `TimeoutError` 가 아니라 `ConnectionError` (`MaxRetryError` → `ReadTimeoutError` 에서) 를 냅니다. 예산보다 약 30초 늦습니다. 마지막 폴링이 마감에 대해 어디에 걸리느냐에 달려 있어서, 같은 호출이 2026-12-10 에는 4.5초에 `TimeoutError` 를 냈습니다.

2026-12-14 에 계정 없이 재현했습니다: `sdk/repro/output_timeout_retry.py` 를 로컬 `/status` 서버에 대고, 태그 v2.4.1 과 v2.5.0 의 `runner.py`·`helpers.py`, `requests` 2.34.2, `urllib3` 2.8.0 으로 돌렸습니다. 응답이 0.3초 걸리면 두 버전 모두 34.4초 뒤 그 `ConnectionError` 를 냈고 마지막 폴링에서 상태 요청이 여섯 번 나갔습니다. 0.02초와 0.6초에서는 둘 다 4.0초에 `TimeoutError`. 결과는 `sdk/results/output_timeout_retry.json`. 2026-12-15 에 upstream 에 [runpod/runpod-python#825](https://github.com/runpod/runpod-python/issues/825) 로 보고했습니다. 2026-12-15 에 실제 엔드포인트에서 다시 돌렸습니다 ([#216](https://github.com/litkhai/notes-on-runpod/issues/216)): 임시 CPU 엔드포인트 (`cpu3c`, vCPU 2개, 끝난 뒤 삭제) 에서 작업 하나를 돌려 두고 `sdk/repro/output_timeout_real.py` 로 `output(timeout=T)` 를 T 3.0–4.3초로 호출했습니다. 클라이언트에서 상태 요청 왕복 0.29–0.65초, Python 3.15.2, `urllib3` 2.8.1. 2.4.1 은 T 4.00–4.15 에서 34.5–35.3초 뒤, 2.5.0 은 T 4.05–4.20 과 4.30 에서 34.7–35.4초 뒤 `ConnectionError` 를 냈습니다. 모든 경우 마지막 폴링이 왕복보다 짧은 0.07–0.21초를 남기고 나갔고 여섯 번 보내졌습니다. 나머지 T 는 모두 예산 0.34초 안에 `TimeoutError`. 결과는 `sdk/results/output_timeout_real_T*.json`. `TimeoutError` 와 함께 `requests.exceptions.ConnectionError` 도 잡고, 예산보다 약 30초 더 걸릴 수 있다고 보세요.

실습은 `runpod~=2.4.0` 을 그대로 두며, 이 범위는 2.5.0 을 고르지 않습니다.

### REST v1 에서 v2 로

REST API 를 직접 부르는 실습은 2026-11-24 에 REST v2 로 옮겼습니다 ([#101](https://github.com/litkhai/notes-on-runpod/issues/101)). `rest.runpod.io` 의 REST v1 은 2026-11-15 에 폐기됐고 호스트가 더는 조회되지 않습니다. 아래 필드 이름은 [v2 스펙](https://api.runpod.io/v2/openapi.json) (경로 75개, 2026-11-24 확인) 기준입니다.

| 항목 | REST v1 | REST v2 |
|---|---|---|
| 기본 주소 | `https://rest.runpod.io/v1` | `https://api.runpod.io/v2` |
| Serverless | `/endpoints` | `/serverless` |
| 네트워크 볼륨 | `/networkvolumes`, `dataCenterId` | `/network-volumes`, `dataCenter` |
| 시작·중지·재시작 | `POST /pods/{id}/start` … | `POST /pods/{id}/action` 에 `{"action": …}` |
| 목록 | JSON 배열 | `{"pods": […], "pagination": …}`, 페이지당 최대 1000 |
| Pod 컴퓨트 | `gpuTypeIds` 목록, `gpuCount`, `cpuFlavorIds`, `vcpuCount` | `gpu: {id, count}` (종류 하나) 또는 `cpu: {id, vcpuCount}` |
| Pod 디스크 | `containerDiskInGb`, `volumeInGb`, `networkVolumeId` | `disk`, `mounts.persistent`, `mounts.network[]`. `persistent` 는 CPU Pod 에서, 그리고 `network` 와 함께 쓰면 거부 |
| SSH | 항상 설정 | `startSsh: true` 일 때만. Pod 이 `ssh.direct.command` 를 돌려줌 |
| Serverless GPU | `gpuTypeIds`, 순서대로 시도 | `gpu.pools` (예: `ADA_24`) 와 `gpu.excludedTypes`, 순서 없음 |
| Serverless 워커 | `workersMin`, `workersMax`, `idleTimeout` | `workers: {min, max, idleTimeout}`. `type` 과 `scaling` 필수 |
| FlashBoot | `true` / `false` | `OFF`, `FLASHBOOT`, `PRIORITY_FLASHBOOT`. 기본값 `OFF` |
| 엔드포인트 과금 | `/billing/endpoints?endpointId=` | `/billing/serverless?serverlessId=` |

**확인한 것 (무료 조회만):** 모든 목록과 `GET /serverless/{id}`, `GET /billing/serverless`, GPU·CPU 카탈로그, `pod/02`–`04` 의 `status` 와 `serverless/03` 의 `deploy.py --dry-run` 을 읽기 전용 scoped 키로 실행했습니다. 그 키로 쓰기를 시도하면 `403 this API key does not grant tags:write` 가 돌아왔습니다. 생성·시작·삭제는 다시 실행하지 않았으므로 각 실습의 "검증" 줄은 v1 실행을 그대로 가리킵니다.

**Runpod 플러그인과 비교.** Runpod Claude Code 플러그인 2.2.1 에는 `/runpod:migrate` 가 있습니다. 이 머신의 `claude` CLI 가 로그인되어 있지 않아, 별도 에이전트가 플러그인의 `runpod-migrate` 스킬을 깨끗한 worktree 에서 API 접근 없이 따라 했습니다. 경로, 요청 본문, 목록 형태, `startSsh` 는 두 결과가 같았습니다.

- **플러그인이 호출 지점을 더 찾았습니다.** `flashboot_alternate.py` 와 `stock_create_probe.py` 는 다른 스크립트의 API 헬퍼를 가져다 써서 손으로 할 때 빠졌고, `active.py` 는 이제 `min` 과 함께 `workers.max`, `idleTimeout` 을 다시 보냅니다. 둘 다 플러그인 결과에서 가져왔습니다.
- **스캐너는 f-string 경로 두 곳** (`/pods/{id}/{action}`) 을 놓쳤고, 두 쪽 모두 코드를 읽어 찾았습니다.
- **v2 에 필드가 없는 두 스크립트** (`supportPublicIp`, 머신 id) 를 v1 에 남겼습니다. 이제는 실행할 수 없으므로 여기서는 v2 로 옮기고 v2 에 없는 값을 기록합니다.
- **풀을 실행 시점에 카탈로그에서 정하고** 제외 목록으로 v1 의 GPU 집합을 정확히 유지합니다. 여기서는 카탈로그를 한 번 읽어 풀을 고정했으므로 각 풀의 다른 카드도 허용됩니다.
- **`timeout: 600000` 을 기억에 의존해 넣었습니다.** 여기서는 스펙 기본값 (300000 ms) 그대로 둡니다.
- **문서는 고치지 않았습니다.** 스캐너가 Markdown 을 제외합니다. 문서는 손으로 고쳤습니다.

### SDK 를 다른 곳으로 향하게 하기

두 base URL 모두 환경변수라서, 코드를 건드리지 않고 모의 서버나 프록시를 가리키게 할 수 있습니다.

| 변수 | 기본값 | 사용처 |
|---|---|---|
| `RUNPOD_ENDPOINT_BASE_URL` | `https://api.runpod.ai/v2` | `Endpoint` / `Job` |
| `RUNPOD_API_BASE_URL` | `https://api.runpod.io` | GraphQL 컨트롤 플레인 |

`RUNPOD_UA_INTEGRATION` 은 User-Agent 에 `Integration/<값>` 을 덧붙입니다. SDK 를 다른 무언가에 내장했고 그것을 아래의 에이전트 감지와 별개로 집계하고 싶을 때 설정합니다.

### SDK 는 자기를 구동하는 AI 에이전트를 보고합니다

모든 클라이언트 호출에는 User-Agent 가 실리는데, SDK 가 환경을 검사해 코딩 에이전트가 키보드를 잡고 있는지 판별합니다. 이 저장소에서 Claude Code 로 실행한 결과입니다.

```python
>>> from runpod import agent, user_agent
>>> agent.detect()
'claude-code'
>>> user_agent.USER_AGENT
'RunPod-Python-SDK/1.12.0 (Darwin 25.6.0; arm64) Language/Python 3.11.14 (via claude-code)'
```

트리거는 `CLAUDECODE=1` 이었습니다. 헤더는 네 부분으로 조립됩니다 — SDK 버전, OS 와 아키텍처, Python 버전, 그리고 `RUNPOD_UA_INTEGRATION` 이 설정돼 있으면 `Integration/<값>`, 에이전트가 감지되면 `(via <에이전트>)`. 레지스트리는 21개 하니스를 다룹니다 — Claude Code, Codex, Cursor, Gemini CLI, Copilot, Cline, Zed, Replit 등 — 그리고 도구 간 식별자를 통일하기 위해 [Hugging Face 의 공개 agent-harnesses 목록](https://github.com/huggingface/huggingface.js/blob/main/packages/tasks/src/agent-harnesses.ts)을 의도적으로 따릅니다. 어떤 도구든 `AI_AGENT` 를 설정해 스스로를 식별할 수도 있는데, 값은 `[A-Za-z0-9._-]` 로 정제되고 64자로 잘려서 헤더를 위조할 수 없습니다.

눈여겨볼 점이 둘 있습니다. 레지스트리는 **순서가 중요**합니다. `cowork` 을 `claude-code` 보다, `cursor-cli` 를 `cursor` 보다 먼저 확인하는데, 넓은 신호가 좁은 신호와 함께 나타날 수 있기 때문입니다. 그리고 밋밋한 `AGENT` 변수는 **일부러 무시**합니다. CI 러너나 셸 설정에서 너무 흔해서, 트래픽이 엉뚱한 값으로 집계되기 때문입니다.

> **클라이언트 쪽에만 적용됩니다.** 워커 자체의 HTTP 경로(`serverless/modules/rp_http.py`)는 이를 사용하지 않으므로, 실행 중인 워커 내부에서 나가는 트래픽에는 태그가 붙지 않습니다. 집계되는 것은 내 컴퓨터에서 하는 호출입니다.

따라서 "AI 에이전트가 이 API 를 호출했다" 는 사실이 Runpod 에 수집됩니다.

### 함께 설치되는 `runpod` CLI

SDK 를 설치하면 `runpod` 명령도 함께 설치됩니다. **`runpodctl` 과 다릅니다.** 그쪽은 Homebrew tap 으로 설치하는 별도의 Go 바이너리입니다. 둘 다 존재하고, 같은 도구가 아닙니다.

```
runpod config    # API 키 저장
runpod pod       # 생성 / 목록 / 접속 / 동기화
runpod exec      # Pod 에서 명령 실행
runpod ssh       # SSH 키 관리
runpod project   # new / start / deploy
```

`runpod project` 는 SDK 에서 가장 덜 알려졌고, 여기 있는 다른 어떤 것과도 가장 다릅니다. 이미지를 아예 빌드하지 않고, 작업 디렉토리를 살아 있는 Pod 으로 동기화합니다.

| 명령 | 하는 일 |
|---|---|
| `new` | 프로젝트 스캐폴딩. 스타터 템플릿: `default`, `llama2` |
| `start` | `runpod.toml` 기반으로 개발용 Pod 을 띄우고, 현재 디렉토리를 rsync 하고, 그곳에 venv 를 만들어 `requirements.txt` 를 설치한 뒤, 변경을 감시하며 재동기화 |
| `deploy` | 결과물을 엔드포인트로 배포 |

`runpod.toml` 은 테이블 두 개를 담습니다.

```toml
[project]
name, uuid, gpu, gpu_count, base_image,
container_disk_size_gb, volume_mount_path, ports, env_vars,
storage_id          # 네트워크 볼륨. 개발 환경이 살아남도록

[runtime]
handler_path, python_version, requirements_path
```

무엇을 동기화할지는 `.runpodignore` 로 제어하며, 기본 제외 항목 `__pycache__/`, `*.pyc`, `.*.swp`, `.git/`, `*.tmp`, `*.log` 위에 얹힙니다.

이 실습들이 가르치는 이미지 빌드 주기와의 맞바꿈은 이렇습니다. 수정이 분 단위가 아니라 초 단위로 Pod 에 반영되지만, Pod 은 떠 있는 내내 과금되고, 최종적으로 배포되는 것은 방금까지 편집하던 그 산출물이 아닙니다.

2.x 에서는 `runpod` 명령이 새 `rp` CLI 로 바뀝니다. 위의 표를 보세요.

### 기억해둘 함정

| 항목 | 이유 |
|---|---|
| `run_sync` 기본 타임아웃 24시간 | 멈춘 작업이 스크립트를 하루 종일 붙잡음 |
| `run_sync` 가 입력을 자동으로 감쌈 | `{"x": 1}` 과 `{"input": {"x": 1}}` 모두 동작. 편하지만 실제 전송 형식이 가려짐 |
| `/runsync` 가 `IN_PROGRESS` 를 반환할 수 있음 | SDK 는 대신 폴링해주지만, 순수 HTTP 호출자는 직접 처리해야 함 |
| 두 상태 검사에서 `CANCELLED` 취급이 다름 | 취소 가능성이 있으면 `job.output()` 사용. 2.4 에서는 둘 다 `JobError` |
| `job.output()` 과 `stream()` 은 1초 간격 폴링 | 실습에는 충분하지만 지연에 민감한 작업에는 촘촘한 루프 |
| `runpod` CLI ≠ `runpodctl` | 이름이 겹치는 서로 다른 도구 |
