---
layout: default
title: Client SDK
permalink: /sdk/client/
---

# Client SDK

<div class="lang" data-lang="en" markdown="1">

## English

The half of the SDK that runs **on your own machine**. The other half is [Worker SDK]({{ '/sdk/worker/' | relative_url }}).

Read out of the installed source at 1.11.0 and 1.12.0, and exercised against a live endpoint. Outputs shown are real. What 2.1.0 changes is in its own section, read from source. The base text was checked against the 2.4.0 source on 2026-11-27; what no longer holds is under *Checked against 2.4.0*.

### Authentication

```python
import runpod
runpod.api_key = os.environ["RUNPOD_API_KEY"]
```

### Calling an endpoint

```python
ep = runpod.Endpoint("ku3jultxavac2v")

ep.run_sync({"name": "SDK"}, timeout=180)
# {'greeting': 'Hello, SDK!', 'worker_id': 'rrlm8trcnfn5of'}
```

- **Input is auto-wrapped.** `{"name": "SDK"}` becomes `{"input": {"name": "SDK"}}`. Passing `{"input": {...}}` yourself also works.
- **`run_sync` falls back to polling.** `/runsync` can return `IN_PROGRESS` rather than a finished job; the SDK notices and waits. Over raw HTTP you write that loop yourself.

<div class="warn" markdown="1">
**`run_sync`'s default timeout is 86,400 seconds — a full day.** A wedged job blocks your script until tomorrow. Pass a realistic value.
</div>

`AsyncioEndpoint` / `AsyncioJob` cover the same ground for `asyncio`, but are not a drop-in swap: there is no `run_sync`, and `output(timeout=0)` raises `TimeoutError` instead of returning what exists — `asyncio.wait_for(coro, 0)` times out even on a coroutine that returns immediately. Always pass a timeout.

Async form returns a `Job`:

```python
job = ep.run({"name": "async"})
job.status()               # 'IN_QUEUE'
job.output(timeout=180)    # {'greeting': 'Hello, async!', ...}
job.status()               # 'COMPLETED'
```

| Method | Behaviour |
|---|---|
| `job.status()` | Current state, cached once final |
| `job.output(timeout=0)` | `0` returns what exists now; above `0` polls every second, raises `TimeoutError` |
| `job.stream()` | Yields partials from a generator handler |
| `job.cancel()` | Cancels the job |

### Seeing what the endpoint is doing

```python
ep.health()
{'jobs': {'completed': 7, 'failed': 5, 'inProgress': 0, 'inQueue': 0, 'retried': 5},
 'workers': {'idle': 2, 'initializing': 0, 'ready': 2, 'running': 0,
             'throttled': 0, 'unhealthy': 0}}
```

That `failed: 5, retried: 5` is a real record of the `{"input": {}}` requests that hung during these labs — the platform retried and failed them, which the HTTP call itself never reported. `purge_queue()` drops anything still queued.

<figure class="shot"><a href="{{ '/assets/img/sdk-client/workers-tab.webp' | relative_url }}"><img src="{{ '/assets/img/sdk-client/workers-tab.webp' | relative_url }}" alt="Workers tab of 01-hello-world: two idle cpu5g-2-8 workers in EUR-IS-1" loading="lazy" width="1400" height="998"></a><figcaption>The console view behind <code>health()</code>'s <code>workers</code>: two idle workers, cpu5g-2-8 in EUR-IS-1, both on the latest release. The tab hides idle workers by default ("2 workers hidden by filters"); clear the filter to see them.</figcaption></figure>

### Job states

```python
FINAL_STATES = ["COMPLETED", "FAILED", "TIMED_OUT"]
is_completed(s) -> s in ["COMPLETED", "FAILED", "TIMED_OUT", "CANCELLED"]
```

<div class="warn" markdown="1">
**The two disagree on `CANCELLED`.** `run_sync` checks the list without it; `job.output()` polls on the function that has it. If cancellation is possible, prefer `output()`. This is 1.12 and 2.1; 2.4 treats `CANCELLED` as final in both and raises `JobError`.
</div>

### Managing infrastructure

| Area | Functions |
|---|---|
| Pods | `create_pod`, `get_pods`, `get_pod`, `stop_pod`, `resume_pod`, `terminate_pod` |
| Endpoints | `create_endpoint`, `get_endpoints`, `update_endpoint_template` |
| Templates | `create_template` |
| Hardware | `get_gpus`, `get_gpu` |
| Account | `get_user`, `update_user_settings` |
| Registries | `create_container_registry_auth`, `update_…`, `delete_…` |

`get_pods()` is the habit worth keeping — it lists everything currently costing money.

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

| Variable | Default | Used by |
|---|---|---|
| `RUNPOD_ENDPOINT_BASE_URL` | `https://api.runpod.ai/v2` | `Endpoint` / `Job` |
| `RUNPOD_API_BASE_URL` | `https://api.runpod.io` | GraphQL control plane |

`RUNPOD_UA_INTEGRATION` appends `Integration/<value>` to the User-Agent.

### The SDK reports which AI agent is driving it

Every client call carries a User-Agent, and the SDK inspects the environment to see whether a coding agent is at the keyboard. Run from this repository, under Claude Code:

```python
>>> from runpod import agent, user_agent
>>> agent.detect()
'claude-code'
>>> user_agent.USER_AGENT
'RunPod-Python-SDK/1.12.0 (Darwin 25.6.0; arm64) Language/Python 3.11.14 (via claude-code)'
```

`CLAUDECODE=1` was the trigger. The registry covers 21 harnesses — Claude Code, Codex, Cursor, Gemini CLI, Copilot, Cline, Zed, Replit and others — and mirrors [Hugging Face's public agent-harnesses list](https://github.com/huggingface/huggingface.js/blob/main/packages/tasks/src/agent-harnesses.ts) so identifiers match across tools. Any tool can self-identify with `AI_AGENT`; the value is sanitised and capped at 64 characters so it cannot forge a header. A bare `AGENT` is deliberately ignored — too common in CI to mean anything.

<div class="note" markdown="1">
**Client-side only.** The worker's own HTTP path does not use it, so traffic from inside a running worker is untagged. It is the calls from your machine that get attributed.
</div>

### The bundled `runpod` CLI

Installing the SDK also installs a `runpod` command. **This is not `runpodctl`**, which is a separate Go binary from a Homebrew tap.

```
runpod config    runpod pod    runpod exec    runpod ssh    runpod project
```

`runpod project` is the least advertised and most interesting: `new` scaffolds a worker (`default` and `llama2` templates), `start` brings up a dev Pod from `runpod.toml`, `deploy` ships it. A hot-reload loop against real GPUs — a different workflow from the image-build cycle these labs use.

In 2.x the `runpod` command is the new `rp` CLI instead — see the table above.

[Full reference in the repo →](https://github.com/litkhai/notes-on-runpod/blob/main/sdk/client.md)

</div>

<div class="lang" data-lang="ko" markdown="1">

## 한국어

SDK 중 **내 컴퓨터에서 도는** 절반입니다. 나머지 절반은 [Worker SDK]({{ '/sdk/worker/' | relative_url }}) 에 있습니다.

1.11.0 과 1.12.0 의 설치된 소스를 읽고 실제 엔드포인트에 실행해 확인했습니다. 아래 출력은 실제 결과입니다. 2.1.0 에서 바뀐 것은 소스를 읽어 별도 섹션에 정리했습니다. 2026-11-27 에 본문을 2.4.0 소스와 다시 대조했고, 더는 맞지 않는 것은 *2.4.0 기준으로 다시 확인* 에 있습니다.

### 인증

```python
import runpod
runpod.api_key = os.environ["RUNPOD_API_KEY"]
```

### 엔드포인트 호출

```python
ep = runpod.Endpoint("ku3jultxavac2v")

ep.run_sync({"name": "SDK"}, timeout=180)
# {'greeting': 'Hello, SDK!', 'worker_id': 'rrlm8trcnfn5of'}
```

- **입력이 자동으로 감싸집니다.** `{"name": "SDK"}` 가 `{"input": {"name": "SDK"}}` 로 바뀝니다. 직접 `{"input": {...}}` 를 넘겨도 동작합니다.
- **`run_sync` 가 폴링으로 전환합니다.** `/runsync` 는 완료된 작업 대신 `IN_PROGRESS` 를 반환할 수 있는데, SDK 가 이를 감지해 기다립니다. 순수 HTTP 로는 이 루프를 직접 짜야 합니다.

<div class="warn" markdown="1">
**`run_sync` 의 기본 타임아웃은 86,400초, 하루입니다.** 멈춘 작업 하나가 스크립트를 내일까지 붙잡습니다. 현실적인 값을 넘기세요.
</div>

`AsyncioEndpoint` / `AsyncioJob` 이 같은 영역을 `asyncio` 용으로 제공하지만 그대로 바꿔 끼울 수는 없습니다. `run_sync` 가 없고, `output(timeout=0)` 은 현재 값을 반환하는 대신 `TimeoutError` 를 냅니다 — `asyncio.wait_for(coro, 0)` 은 즉시 반환하는 코루틴에도 타임아웃을 냅니다. 타임아웃을 반드시 넘기세요.

비동기 형태는 `Job` 을 반환합니다.

```python
job = ep.run({"name": "async"})
job.status()               # 'IN_QUEUE'
job.output(timeout=180)    # {'greeting': 'Hello, async!', ...}
job.status()               # 'COMPLETED'
```

| 메서드 | 동작 |
|---|---|
| `job.status()` | 현재 상태. 최종 상태가 되면 캐시 |
| `job.output(timeout=0)` | `0` 이면 현재 값 즉시 반환, 초과면 1초 간격 폴링 후 `TimeoutError` |
| `job.stream()` | 제너레이터 핸들러의 조각을 순차 반환 |
| `job.cancel()` | 작업 취소 |

### 엔드포인트 상태 확인

```python
ep.health()
{'jobs': {'completed': 7, 'failed': 5, 'inProgress': 0, 'inQueue': 0, 'retried': 5},
 'workers': {'idle': 2, 'initializing': 0, 'ready': 2, 'running': 0,
             'throttled': 0, 'unhealthy': 0}}
```

여기 `failed: 5, retried: 5` 는 이 실습 중 멈췄던 `{"input": {}}` 요청들의 실제 기록입니다. 플랫폼이 재시도하고 실패시켰지만 HTTP 호출 자체로는 알 수 없던 사실입니다. `purge_queue()` 는 대기 중인 작업을 비웁니다.

<figure class="shot"><a href="{{ '/assets/img/sdk-client/workers-tab.webp' | relative_url }}"><img src="{{ '/assets/img/sdk-client/workers-tab.webp' | relative_url }}" alt="01-hello-world 의 Workers 탭: EUR-IS-1 의 유휴 cpu5g-2-8 워커 두 개" loading="lazy" width="1400" height="998"></a><figcaption><code>health()</code> 의 <code>workers</code> 에 해당하는 콘솔 화면: 유휴 워커 두 개, EUR-IS-1 의 cpu5g-2-8, 둘 다 최신 릴리스. 이 탭은 기본으로 유휴 워커를 숨긴다 ("2 workers hidden by filters"). 필터를 지워야 보인다.</figcaption></figure>

### 작업 상태

```python
FINAL_STATES = ["COMPLETED", "FAILED", "TIMED_OUT"]
is_completed(s) -> s in ["COMPLETED", "FAILED", "TIMED_OUT", "CANCELLED"]
```

<div class="warn" markdown="1">
**둘이 `CANCELLED` 취급을 다르게 합니다.** `run_sync` 는 `CANCELLED` 가 빠진 목록을 확인하고, `job.output()` 은 포함된 함수로 폴링합니다. 취소 가능성이 있으면 `output()` 을 쓰세요. 1.12 와 2.1 의 이야기이고, 2.4 는 두 곳 모두 `CANCELLED` 를 최종 상태로 보고 `JobError` 를 던집니다.
</div>

### 인프라 관리

| 영역 | 함수 |
|---|---|
| Pod | `create_pod`, `get_pods`, `get_pod`, `stop_pod`, `resume_pod`, `terminate_pod` |
| 엔드포인트 | `create_endpoint`, `get_endpoints`, `update_endpoint_template` |
| 템플릿 | `create_template` |
| 하드웨어 | `get_gpus`, `get_gpu` |
| 계정 | `get_user`, `update_user_settings` |
| 레지스트리 | `create_container_registry_auth`, `update_…`, `delete_…` |

`get_pods()` 는 습관으로 삼을 만합니다. 지금 비용이 나가고 있는 모든 것을 나열해 줍니다.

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

| 변수 | 기본값 | 사용처 |
|---|---|---|
| `RUNPOD_ENDPOINT_BASE_URL` | `https://api.runpod.ai/v2` | `Endpoint` / `Job` |
| `RUNPOD_API_BASE_URL` | `https://api.runpod.io` | GraphQL 컨트롤 플레인 |

`RUNPOD_UA_INTEGRATION` 은 User-Agent 에 `Integration/<값>` 을 덧붙입니다.

### SDK 는 자기를 구동하는 AI 에이전트를 보고합니다

모든 클라이언트 호출에는 User-Agent 가 실리고, SDK 가 환경을 검사해 코딩 에이전트가 키보드를 잡고 있는지 확인합니다. 이 저장소에서 Claude Code 로 실행한 결과입니다.

```python
>>> from runpod import agent, user_agent
>>> agent.detect()
'claude-code'
>>> user_agent.USER_AGENT
'RunPod-Python-SDK/1.12.0 (Darwin 25.6.0; arm64) Language/Python 3.11.14 (via claude-code)'
```

트리거는 `CLAUDECODE=1` 이었습니다. 레지스트리는 21개 하니스를 다루며 — Claude Code, Codex, Cursor, Gemini CLI, Copilot, Cline, Zed, Replit 등 — 도구 간 식별자를 맞추기 위해 [Hugging Face 의 공개 agent-harnesses 목록](https://github.com/huggingface/huggingface.js/blob/main/packages/tasks/src/agent-harnesses.ts)을 따릅니다. 어떤 도구든 `AI_AGENT` 로 스스로를 식별할 수 있고, 값은 정제 후 64자로 잘려 헤더를 위조할 수 없습니다. 밋밋한 `AGENT` 는 일부러 무시합니다. CI 에서 너무 흔해 의미가 없기 때문입니다.

<div class="note" markdown="1">
**클라이언트 쪽에만 적용됩니다.** 워커 자체의 HTTP 경로는 이를 쓰지 않으므로 실행 중인 워커 내부 트래픽에는 태그가 붙지 않습니다. 집계되는 것은 내 컴퓨터에서 하는 호출입니다.
</div>

### 함께 설치되는 `runpod` CLI

SDK 를 설치하면 `runpod` 명령도 함께 설치됩니다. **`runpodctl` 과 다릅니다** — 그쪽은 Homebrew tap 으로 설치하는 별도의 Go 바이너리입니다.

```
runpod config    runpod pod    runpod exec    runpod ssh    runpod project
```

`runpod project` 가 가장 덜 알려져 있으면서 흥미롭습니다. `new` 는 워커를 스캐폴딩하고(`default`, `llama2` 템플릿), `start` 는 `runpod.toml` 기반 개발용 Pod 를 띄우고, `deploy` 는 배포합니다. 실제 GPU 를 상대로 하는 핫 리로드 루프이며, 이 실습들의 이미지 빌드 주기와는 다른 워크플로입니다.

2.x 에서는 `runpod` 명령이 새 `rp` CLI 로 바뀝니다. 위의 표를 보세요.

[저장소에서 전체 레퍼런스 보기 →](https://github.com/litkhai/notes-on-runpod/blob/main/sdk/client.md)

</div>

<div class="lang" data-lang="zh" markdown="1">

## 简体中文

SDK 中**在你自己的机器上**运行的那一半。另一半是 [Worker SDK]({{ '/sdk/worker/' | relative_url }})。

内容读自 1.11.0 和 1.12.0 已安装的源码，并在真实的 endpoint 上实际调用过。展示的输出都是真实的。2.1.0 的变化单独成节，同样读自源码。2026-11-27 对照 2.4.0 源码复查了正文，不再成立的内容见“对照 2.4.0 复查”。

### 认证

```python
import runpod
runpod.api_key = os.environ["RUNPOD_API_KEY"]
```

### 调用 endpoint

```python
ep = runpod.Endpoint("ku3jultxavac2v")

ep.run_sync({"name": "SDK"}, timeout=180)
# {'greeting': 'Hello, SDK!', 'worker_id': 'rrlm8trcnfn5of'}
```

- **输入会被自动包装。** `{"name": "SDK"}` 会变成 `{"input": {"name": "SDK"}}`。自己传入 `{"input": {...}}` 也可以。
- **`run_sync` 会退回到轮询。** `/runsync` 可能返回 `IN_PROGRESS` 而不是已完成的 job；SDK 会察觉并等待。如果直接用 HTTP，这个循环需要你自己写。

<div class="warn" markdown="1">
**`run_sync` 的默认超时是 86,400 秒——整整一天。** 一个卡住的 job 会把你的脚本阻塞到明天。请传入一个现实的值。
</div>

`AsyncioEndpoint` / `AsyncioJob` 为 `asyncio` 提供同样的功能，但不能直接替换：没有 `run_sync`，而且 `output(timeout=0)` 会抛出 `TimeoutError`，而不是返回已有的结果——`asyncio.wait_for(coro, 0)` 即使对立即返回的协程也会超时。请始终传入 timeout。

异步形式返回一个 `Job`：

```python
job = ep.run({"name": "async"})
job.status()               # 'IN_QUEUE'
job.output(timeout=180)    # {'greeting': 'Hello, async!', ...}
job.status()               # 'COMPLETED'
```

| 方法 | 行为 |
|---|---|
| `job.status()` | 当前状态，到达最终状态后会被缓存 |
| `job.output(timeout=0)` | `0` 返回当前已有的结果；大于 `0` 时每秒轮询一次，超时抛出 `TimeoutError` |
| `job.stream()` | 从 generator handler 逐个产出部分结果 |
| `job.cancel()` | 取消 job |

### 查看 endpoint 在做什么

```python
ep.health()
{'jobs': {'completed': 7, 'failed': 5, 'inProgress': 0, 'inQueue': 0, 'retried': 5},
 'workers': {'idle': 2, 'initializing': 0, 'ready': 2, 'running': 0,
             'throttled': 0, 'unhealthy': 0}}
```

其中的 `failed: 5, retried: 5` 真实记录了这些实验期间卡住的 `{"input": {}}` 请求——平台对它们进行了重试并判定失败，而 HTTP 调用本身从未报告这一点。`purge_queue()` 会丢弃仍在队列中的所有内容。

<figure class="shot"><a href="{{ '/assets/img/sdk-client/workers-tab.webp' | relative_url }}"><img src="{{ '/assets/img/sdk-client/workers-tab.webp' | relative_url }}" alt="01-hello-world 的 Workers 标签页：EUR-IS-1 中两个空闲的 cpu5g-2-8 worker" loading="lazy" width="1400" height="998"></a><figcaption>对应 <code>health()</code> 中 <code>workers</code> 的控制台视图：两个空闲 worker，EUR-IS-1 的 cpu5g-2-8，都在最新 release 上。该标签页默认隐藏空闲 worker（"2 workers hidden by filters"），清除筛选后才能看到。</figcaption></figure>

### Job 状态

```python
FINAL_STATES = ["COMPLETED", "FAILED", "TIMED_OUT"]
is_completed(s) -> s in ["COMPLETED", "FAILED", "TIMED_OUT", "CANCELLED"]
```

<div class="warn" markdown="1">
**两者对 `CANCELLED` 的看法不一致。** `run_sync` 检查的是不含它的列表；`job.output()` 轮询时用的是包含它的函数。如果可能发生取消，优先使用 `output()`。这是 1.12 和 2.1 的情况；2.4 中两者都把 `CANCELLED` 视为最终状态并抛出 `JobError`。
</div>

### 管理基础设施

| 领域 | 函数 |
|---|---|
| Pod | `create_pod`、`get_pods`、`get_pod`、`stop_pod`、`resume_pod`、`terminate_pod` |
| Endpoint | `create_endpoint`、`get_endpoints`、`update_endpoint_template` |
| Template | `create_template` |
| 硬件 | `get_gpus`、`get_gpu` |
| 账号 | `get_user`、`update_user_settings` |
| Registry | `create_container_registry_auth`、`update_…`、`delete_…` |

`get_pods()` 是值得养成的习惯——它会列出当前所有正在花钱的东西。

### 2.x 中的变化

`runpod` 2.0.0 于 2026-10-30 发布到 PyPI，2.1.0 于 2026-11-03 发布。2026-11-05 读取了已安装的 2.1.0 源码并与 1.12.0 对比；`get_gpus`、`get_gpu`、`get_endpoints` 和 `get_pods` 在真实账号上以只读方式调用过。没有用 2.x 创建任何资源。

| | 1.12.0 | 2.1.0 |
|---|---|---|
| `Endpoint`、`Job`、`AsyncioEndpoint` | | 未变——`runpod/endpoint/` 包完全相同 |
| Pod、template、endpoint 和 GPU 调用 | GraphQL | `https://api.runpod.io/v2` 上的 REST——`/v2/pods`、`/v2/templates`、`/v2/serverless`、`/v2/catalog/gpus`。`get_user` 和 `update_container_registry_auth` 仍使用 GraphQL |
| `get_gpus()` 的一个条目 | `id`、`displayName`、`memoryInGb` | `id`、`name`、`memory`、`price`、`maxCount`、`pool`、… |
| `get_endpoints()` 的一个条目 | GraphQL 字段 | `gpu.pools`、`workers.min` / `max` / `idleTimeout`、取值为 `"OFF"` 或 `"FLASHBOOT"` 的 `flashboot`、`requestUrls` |
| 一个 Pod | `desiredStatus`、`imageName`、`costPerHr`、`uptimeSeconds`、`runtime.ports[].publicPort` | `status`、`image`、`cost`、`runtime.uptime`、`runtime.ports[].public`——取自 2.1.0 CLI 自身的代码；当时没有可获取的 Pod |
| 为 CPU Pod 调用 `create_pod` | 按原样发送 | 需要 `<flavor>-<vCPU>-<memory>` 形式的 `instance_id`；在发送任何内容之前就拒绝没有 network volume 的 `volume_mount_path`、`support_public_ip`、`country_code`、`min_download` 和 `min_upload` |
| `create_endpoint` | `gpu_ids` 原样传给 GraphQL | `gpu_ids` 中的 `-<type>` 条目变为 `gpu.excludedTypes` |
| `runpod` 命令 | 下文的 click CLI | 新的 CLI `rp`，`runpod` 作为别名：`catalog`、`endpoint`、`flash`、`pod`、`volume`、`secret`、`registry`、`logs`、`ssh`、`login`、`update`。`runpod project` 和 `runpod exec` 已移除 |
| User-Agent | `RunPod-Python-SDK/1.12.0 …` | 格式相同，版本为 `2.1.0`；agent 检测未变 |

<div class="warn" markdown="1">
**为 1.x 编写的代码在 2.x 上可能静默失败。** Pod 不再有 `desiredStatus`，所以像 `p.get("desiredStatus") == "RUNNING"` 这样的过滤条件什么也不返回——基于它构建的防护也就不再起作用。正因如此，Pod 实验在 2026-11-24 之前一直固定使用 `runpod~=1.12.0`，之后移植到 2.4.0 并重新运行（[#126](https://github.com/litkhai/notes-on-runpod/issues/126)）。
</div>

SDK 使用 `api.runpod.io` 上的 `/v2` 路径，即 REST v2（[规范](https://api.runpod.io/v2/openapi.json)）。位于 `https://rest.runpod.io/v1` 的 REST v1 已于 2026-11-15 停用，该主机已无法解析（2026-11-24 检查，[#101](https://github.com/litkhai/notes-on-runpod/issues/101)）。

上游的 `CHANGELOG.md` 把 2.0.0 的说明标成了第二个 `2.1.0` 小节，日期为 2026-10-28。GitHub release `v2.0.0` 在 `2.0.0` 下记载了这些说明，PyPI 和 tag 也一致表明 2.0.0 发布于 2026-10-30。

### 从 2.1 到 2.4

2.2.0 于 2026-11-09、2.3.0 于 2026-11-17、2.4.0 于 2026-11-20 发布到 PyPI。2026-11-25 读取 2.4.0 的 wheel 并与 2.1.0 对比（[#134](https://github.com/litkhai/notes-on-runpod/issues/134)）；`JobError` 两行用桩客户端实际运行过，其余没有调用。

| | 2.4.0 |
|---|---|
| 失败的 job | `run_sync` 和 `job.output()` 在 `FAILED`、`TIMED_OUT`、`CANCELLED` 时抛出 `runpod.error.JobError`（`job_id`、`status`、`error`），2.1 则返回 `None`。对返回 `FAILED` 的桩客户端调用 `run_sync`：`JobError: job j1 FAILED: boom`。原来检查 `None` 的代码现在需要 `try` |
| `CANCELLED` | `run_sync` 和 `job.output()` 视为最终状态；`stream()` 不是（见“对照 2.4.0 复查”）——2.4.1 已修复（见下） |
| 凭据 profile | `RUNPOD_PROFILE` 选择 `~/.runpod/config.toml` 中的 profile（用 `rp login --profile NAME` 保存）；未设置时为 `default` |
| 主机 | 在 `RUNPOD_ENDPOINT_BASE_URL` 之外新增 `RUNPOD_CONSOLE_URL` 和 `RUNPOD_PROXY_DOMAIN`，每次调用时读取 |
| network volume 文件 | 新增通过 S3 兼容 API 的可续传上传和下载，超过 64 MiB 用 multipart，续传状态在 `~/.runpod/transfers` |
| User-Agent | 调用可以带上 `Integration/<name>`；`runpod.apps` 运行时发送 `Integration/apps` |

### 对照 2.4.0 复查

本页其余内容读自 1.11.0 和 1.12.0。2026-11-27 把其中每条说法与当前版本 2.4.0 wheel 的源码逐一对照（[#166](https://github.com/litkhai/notes-on-runpod/issues/166)）。下表是不再成立或本来就不对的内容，其余仍然成立。只读了源码——表中内容均未实际运行。

| 正文中的说法 | 2.4.0 |
|---|---|
| 2.4 中 `CANCELLED` 是最终状态 | 仅对 `run_sync` 和 `job.output()`。`job.stream()` 和异步 `stream()` 仍只在 `COMPLETED`、`FAILED`、`TIMED_OUT` 时停止，因此对已取消的 job 会一直轮询——2.4.1 已修复（见下） |
| `RUNPOD_API_BASE_URL` 指向 GraphQL 控制平面 | 它也是所有 REST v2 调用的基地址：Pod、模板、Serverless、目录、镜像仓库凭据 |
| 基础设施函数 | 名称不变。`resume_pod(..., gpu_count=…)` 会抛出 `ValueError`；`stop_pod` 和 `terminate_pod` 不再接受 `api_key`；`update_user_settings` 以及镜像仓库凭据的创建和删除改走 REST v2。REST 调用遇 429 会重试：3 次，最多等待 60 秒，超时 30 秒 |
| `get_pods()` 列出所有在计费的资源 | 只调用一次 `GET /v2/pods`：仅第一页 |
| 每个客户端调用都带 User-Agent | 仅控制平面调用。`Endpoint`、`Job` 和 `AsyncioEndpoint` 发送 HTTP 库的默认值；1.12 也一样 |
| worker 流量不带标记 | 带：worker 的 HTTP 会话发送附带 agent 后缀的 SDK User-Agent；1.12 也一样 |
| 输入若不是 `{"input": …}` 就会被包装 | `{"input": {}}` 会被再包一层，`AsyncioEndpoint.run` 总是包装；1.12 也一样——2.4.1 已修复（见下） |
| 每次调用都读取主机地址 | `Endpoint` 和 `Job` 只在 `import runpod` 时读取一次 `RUNPOD_ENDPOINT_BASE_URL` |
| CLI 去掉了 `project` 和 `exec` | `config` 也去掉了 |

### 从 2.4.0 到 2.4.1

2.4.1 于 2026-12-01 发布到 PyPI。2026-12-07 读取 2.4.1 wheel 并与 2.4.0 对比（[#172](https://github.com/litkhai/notes-on-runpod/issues/172)）；当时只读源码，2026-12-10 已运行（见下）。`api/`、User-Agent 代码和主机设置没有变化。

| | 2.4.1 |
|---|---|
| `CANCELLED` | 处处都是最终状态：两个客户端的 `stream()` 都会在此停止，最终响应没有 `stream` 键时也不再出错 |
| 输入包装 | `run`、`run_sync` 和 `AsyncioEndpoint.run` 只在没有 `input` 键时包装；`{"input": {}}` 原样发送。`{"input": None}` 这样的假值也不再被包装 |
| `run_sync(timeout=…)` | POST 和轮询共用一个墙钟时间预算；超时后才到的结果会抛出 `TimeoutError` |
| `job.output(timeout>0)` | 按经过的时间计算，每次状态请求最多 10 秒。异步 `output()` 在默认值 `0` 下不再抛异常，而是像同步版一样返回当前结果 |
| 重试 | 客户端的重试适配器（5 次，back-off 1，针对 408 和 429）现在也挂在 `https://` 上；2.4.0 只挂在 `http://`，所以生产调用从不重试 |
| CLI SSH | `rp ssh` 把 Pod 主机密钥固定在 `~/.runpod/known_hosts`，拒绝变化的密钥，而不是全部接受 |

**2026-12-10 运行**（[#196](https://github.com/litkhai/notes-on-runpod/issues/196)）：用 2.4.0 和 2.4.1 客户端发出相同调用，端点为以 2.4.1 运行实验 06 探针 worker 的 CPU 端点。结果见 `sdk/results/client_2.4.0_vs_2.4.1.json`。

| 调用 | 2.4.0 | 2.4.1 |
|---|---|---|
| `https://` 重试 | 无（`max_retries` 0） | 5 次，与 `http://` 相同 |
| 提交 6 秒后取消的任务上调用 `job.stream()` | 75 秒后仍在轮询 | 立即返回，无分块 |
| 20 秒任务上 `job.output(timeout=4)` | 5.6 秒后 `TimeoutError` | 4.5 秒后 `TimeoutError` |
| 20 秒任务上 `run_sync(…, timeout=5)` | 5.0 秒后 `requests` `ReadTimeout` | 相同，不是 `TimeoutError` |
| 传入 `{"input": {…}}` | 原样发送 | 原样发送 |

- **任务超时后 `run_sync` 仍抛出 `requests.exceptions.ReadTimeout`**：`/runsync` 的 POST 会等待结果，HTTP 读取超时先于轮询预算到期。两者都要捕获。
- 未验证：空字典的 `{"input": {}}`（探针无法与 `{}` 区分）以及 `AsyncioEndpoint`。被取消的任务在取消前尚未产生任何分块。

### 从 2.4.1 到 2.5.0

2.5.0 于 2026-12-11 发布到 PyPI。需要 Python 3.11 或更高版本，并新增 CLI 命令；`endpoint/runner.py` 与 2.4.1 仅类型注解不同。2026-12-14 运行（[#198](https://github.com/litkhai/notes-on-runpod/issues/198)）；结果见 `sdk/results/client_2.5.0.json`。

| | 2.5.0 |
|---|---|
| 2026-12-10 的客户端调用 | 与 2.4.1 相同：`https://` 重试、`stream()` 在 `CANCELLED` 时结束、`{"input": …}` 原样发送、`run_sync(timeout=5)` 抛出 `requests` `ReadTimeout` |
| 20 秒任务上 `job.output(timeout=4)` | 约 35 秒后 `ConnectionError`，六次全部如此，**同一天 2.4.1 也一样**；2026-12-10 时 2.4.1 在 4.5 秒抛出 `TimeoutError`。并非 2.5.0 的变化，原因见下文 |
| `rp template list` | 无 GraphQL 权限的密钥可用 |
| `rp datacenter list`、`rp account` | 无 GraphQL 权限的密钥返回 `Unauthorized`：两者都调用 GraphQL（`rp_cli/datacenter.py` 和 `rp_cli/user.py` 中的 `run_graphql_query`） |

**`job.output(timeout)` 为何可能耗时约 35 秒**（[#207](https://github.com/litkhai/notes-on-runpod/issues/207)）。当一次状态轮询开始时剩余预算少于服务器的响应时间，请求超时就是这段很短的余量，读取随之超时。客户端的重试适配器 `Retry(total=5, backoff_factor=1)` 会对 GET 的读取超时进行重试：以同样短的超时再试五次，之间分别退避 0、2、4、8、16 秒。随后 `requests` 抛出的是 `ConnectionError`（源自 `MaxRetryError` → `ReadTimeoutError`），而不是 `TimeoutError`，比预算晚约 30 秒。是否发生取决于最后一次轮询相对截止时间落在何处，因此同一调用在 2026-12-10 于 4.5 秒抛出了 `TimeoutError`。

2026-12-14 在不使用账户的情况下复现：用 `sdk/repro/output_timeout_retry.py` 对接本地 `/status` 服务器，使用标签 v2.4.1 和 v2.5.0 的 `runner.py`、`helpers.py`，`requests` 2.34.2，`urllib3` 2.8.0。响应耗时 0.3 秒时，两个版本都在 34.4 秒后抛出上述 `ConnectionError`，最后一次轮询发出六次状态请求；0.02 秒和 0.6 秒时两者都在 4.0 秒抛出 `TimeoutError`。结果见 `sdk/results/output_timeout_retry.json`。2026-12-15 已向上游报告：[runpod/runpod-python#825](https://github.com/runpod/runpod-python/issues/825)。2026-12-15 在真实端点上重新运行（[#216](https://github.com/litkhai/notes-on-runpod/issues/216)）：在临时 CPU 端点（`cpu3c`，2 vCPU，结束后删除）上保持一个作业运行，用 `sdk/repro/output_timeout_real.py` 以 T 3.0–4.3 秒调用 `output(timeout=T)`。客户端状态请求往返 0.29–0.65 秒，Python 3.15.2，`urllib3` 2.8.1。2.4.1 在 T 4.00–4.15 时于 34.5–35.3 秒后、2.5.0 在 T 4.05–4.20 和 4.30 时于 34.7–35.4 秒后抛出 `ConnectionError`。每次最后一次轮询发出时只剩 0.07–0.21 秒，短于往返时间，并被发送了六次。其余 T 都在预算后 0.34 秒内抛出 `TimeoutError`。结果见 `sdk/results/output_timeout_real_T*.json`。除 `TimeoutError` 外也要捕获 `requests.exceptions.ConnectionError`，并预留比预算多约 30 秒的时间。

实验仍保留 `runpod~=2.4.0`，该范围不会选中 2.5.0。

### 从 REST v1 到 v2

直接调用 REST API 的实验已于 2026-11-24 迁移到 REST v2（[#101](https://github.com/litkhai/notes-on-runpod/issues/101)）。`rest.runpod.io` 上的 REST v1 已于 2026-11-15 停用，该主机已无法解析。下列字段名来自 [v2 规范](https://api.runpod.io/v2/openapi.json)（75 个路径，2026-11-24 读取）。

| 项目 | REST v1 | REST v2 |
|---|---|---|
| 基础地址 | `https://rest.runpod.io/v1` | `https://api.runpod.io/v2` |
| Serverless | `/endpoints` | `/serverless` |
| Network volume | `/networkvolumes`、`dataCenterId` | `/network-volumes`、`dataCenter` |
| 启动、停止、重启 | `POST /pods/{id}/start` … | `POST /pods/{id}/action`，附 `{"action": …}` |
| 列表 | JSON 数组 | `{"pods": […], "pagination": …}`，每页最多 1000 |
| Pod 计算资源 | `gpuTypeIds` 列表、`gpuCount`、`cpuFlavorIds`、`vcpuCount` | `gpu: {id, count}`（一种类型）或 `cpu: {id, vcpuCount}` |
| Pod 磁盘 | `containerDiskInGb`、`volumeInGb`、`networkVolumeId` | `disk`、`mounts.persistent`、`mounts.network[]`；CPU Pod 上或与 `network` 同时使用时拒绝 `persistent` |
| SSH | 始终配置 | 仅在 `startSsh: true` 时配置；Pod 返回 `ssh.direct.command` |
| Serverless GPU | `gpuTypeIds`，按顺序尝试 | `gpu.pools`（如 `ADA_24`）加 `gpu.excludedTypes`，没有顺序 |
| Serverless worker | `workersMin`、`workersMax`、`idleTimeout` | `workers: {min, max, idleTimeout}`；`type` 和 `scaling` 必填 |
| FlashBoot | `true` / `false` | `OFF`、`FLASHBOOT`、`PRIORITY_FLASHBOOT`；默认 `OFF` |
| Endpoint 计费 | `/billing/endpoints?endpointId=` | `/billing/serverless?serverlessId=` |

**已验证（仅免费读取）：** 所有列表以及 `GET /serverless/{id}`、`GET /billing/serverless`、GPU 和 CPU 目录，以及 `pod/02`–`04` 的 `status` 和 `serverless/03` 的 `deploy.py --dry-run`，均使用只读的 scoped key 运行。用该 key 写入时返回 `403 this API key does not grant tags:write`。创建、启动和删除没有重新运行，因此各实验的“已验证”说明仍指向 v1 的运行。

**与 Runpod 插件的对比。** Runpod Claude Code 插件 2.2.1 提供 `/runpod:migrate`。这台机器上的 `claude` CLI 未登录，因此由另一个 agent 在干净的 worktree 中、无 API 访问的情况下按插件的 `runpod-migrate` skill 执行。两者在路径、请求体、列表格式和 `startSsh` 上一致。

- **插件找到了更多调用点。** `flashboot_alternate.py` 和 `stock_create_probe.py` 复用了另一个脚本的 API 辅助函数，手工迁移时漏掉了；`active.py` 现在会与 `min` 一起重新发送 `workers.max` 和 `idleTimeout`。这两处都采纳了插件的结果。
- **它的扫描器漏掉了两个 f-string 路径**（`/pods/{id}/{action}`）；两边都是通过阅读代码找到的。
- **它把两个脚本留在 v1 上**，因为 v2 缺少字段（`supportPublicIp`、机器 id）。这已无法运行；这里把它们迁到 v2，并记录 v2 缺少的值。
- **它在运行时从目录解析池**，用排除项精确保留 v1 的 GPU 集合；这里根据一次目录读取固定了池，因此每个池中的其他卡也会被接受。
- **它凭记忆设置了 `timeout: 600000`**；这里保留规范默认值（300000 ms）。
- **它没有修改文档**——它的扫描器不处理 Markdown。文档是手工修改的。

### 让 SDK 指向其他地址

| 变量 | 默认值 | 使用者 |
|---|---|---|
| `RUNPOD_ENDPOINT_BASE_URL` | `https://api.runpod.ai/v2` | `Endpoint` / `Job` |
| `RUNPOD_API_BASE_URL` | `https://api.runpod.io` | GraphQL 控制平面 |

`RUNPOD_UA_INTEGRATION` 会在 User-Agent 后追加 `Integration/<value>`。

### SDK 会报告是哪个 AI agent 在驱动它

每次客户端调用都带有 User-Agent，SDK 会检查环境，判断是否有 coding agent 在操作。在本仓库中、于 Claude Code 下运行：

```python
>>> from runpod import agent, user_agent
>>> agent.detect()
'claude-code'
>>> user_agent.USER_AGENT
'RunPod-Python-SDK/1.12.0 (Darwin 25.6.0; arm64) Language/Python 3.11.14 (via claude-code)'
```

触发条件是 `CLAUDECODE=1`。注册表涵盖 21 种 harness——Claude Code、Codex、Cursor、Gemini CLI、Copilot、Cline、Zed、Replit 等——并与 [Hugging Face's public agent-harnesses list](https://github.com/huggingface/huggingface.js/blob/main/packages/tasks/src/agent-harnesses.ts) 保持一致，使各工具之间的标识符相同。任何工具都可以通过 `AI_AGENT` 自报身份；该值会被清洗并限制在 64 个字符以内，因此无法伪造 header。单独的 `AGENT` 被刻意忽略——它在 CI 中太常见，没有意义。

<div class="note" markdown="1">
**仅限客户端。** worker 自身的 HTTP 路径不使用它，因此来自运行中 worker 内部的流量不会被打标记。被归因的是从你的机器发出的调用。
</div>

### 附带的 `runpod` CLI

安装 SDK 时也会安装一个 `runpod` 命令。**它不是 `runpodctl`**，后者是来自 Homebrew tap 的独立 Go 二进制程序。

```
runpod config    runpod pod    runpod exec    runpod ssh    runpod project
```

`runpod project` 宣传最少，却最有意思：`new` 搭建一个 worker 脚手架（`default` 和 `llama2` 模板），`start` 依据 `runpod.toml` 启动一个开发用 Pod，`deploy` 将其发布。这是一个针对真实 GPU 的热重载循环——与这些实验所用的镜像构建循环是不同的工作流。

在 2.x 中，`runpod` 命令改为新的 `rp` CLI——见上表。

[仓库中的完整参考 →](https://github.com/litkhai/notes-on-runpod/blob/main/sdk/client.md)

</div>

<div class="lang" data-lang="ja" markdown="1">

## 日本語

SDK のうち**自分のマシンで**動く側の半分です。もう半分は [Worker SDK]({{ '/sdk/worker/' | relative_url }}) です。

1.11.0 と 1.12.0 のインストール済みソースから読み取り、実際の endpoint に対して動かしました。示している出力は本物です。2.1.0 での変更は、ソースから読み取って別のセクションにまとめています。2026-11-27 に本文を 2.4.0 のソースと照合し直しました。成り立たなくなった点は「2.4.0 で再確認」にあります。

### 認証

```python
import runpod
runpod.api_key = os.environ["RUNPOD_API_KEY"]
```

### endpoint の呼び出し

```python
ep = runpod.Endpoint("ku3jultxavac2v")

ep.run_sync({"name": "SDK"}, timeout=180)
# {'greeting': 'Hello, SDK!', 'worker_id': 'rrlm8trcnfn5of'}
```

- **入力は自動でラップされます**：`{"name": "SDK"}` は `{"input": {"name": "SDK"}}` になります。自分で `{"input": {...}}` を渡しても動きます。
- **`run_sync` はポーリングにフォールバックします**：`/runsync` は完了した job ではなく `IN_PROGRESS` を返すことがあり、SDK はそれに気づいて待ちます。生の HTTP ではこのループを自分で書くことになります。

<div class="warn" markdown="1">
**`run_sync` のデフォルトのタイムアウトは 86,400 秒、つまり丸 1 日です。** 固まった job があるとスクリプトは明日までブロックされます。現実的な値を渡してください。
</div>

`AsyncioEndpoint` / `AsyncioJob` は `asyncio` 向けに同じ機能を提供しますが、そのまま置き換えられるわけではありません。`run_sync` はなく、`output(timeout=0)` は既にある結果を返すのではなく `TimeoutError` を送出します。`asyncio.wait_for(coro, 0)` は即座に返るコルーチンでもタイムアウトするためです。タイムアウトは必ず渡してください。

非同期形式は `Job` を返します。

```python
job = ep.run({"name": "async"})
job.status()               # 'IN_QUEUE'
job.output(timeout=180)    # {'greeting': 'Hello, async!', ...}
job.status()               # 'COMPLETED'
```

| メソッド | 動作 |
|---|---|
| `job.status()` | 現在の状態。最終状態になるとキャッシュされる |
| `job.output(timeout=0)` | `0` なら今ある結果を返す。`0` より大きければ毎秒ポーリングし、`TimeoutError` を送出 |
| `job.stream()` | generator handler からの部分結果を順に返す |
| `job.cancel()` | job をキャンセル |

### endpoint が何をしているかを見る

```python
ep.health()
{'jobs': {'completed': 7, 'failed': 5, 'inProgress': 0, 'inQueue': 0, 'retried': 5},
 'workers': {'idle': 2, 'initializing': 0, 'ready': 2, 'running': 0,
             'throttled': 0, 'unhealthy': 0}}
```

この `failed: 5, retried: 5` は、これらのラボの途中で固まった `{"input": {}}` リクエストの実際の記録です。プラットフォームはそれらをリトライして失敗としましたが、HTTP 呼び出し自体はそれを一切報告しませんでした。`purge_queue()` はキューに残っているものをすべて破棄します。

<figure class="shot"><a href="{{ '/assets/img/sdk-client/workers-tab.webp' | relative_url }}"><img src="{{ '/assets/img/sdk-client/workers-tab.webp' | relative_url }}" alt="01-hello-world の Workers タブ：EUR-IS-1 のアイドルな cpu5g-2-8 ワーカー 2 つ" loading="lazy" width="1400" height="998"></a><figcaption><code>health()</code> の <code>workers</code> に当たるコンソール画面：アイドルなワーカー 2 つ、EUR-IS-1 の cpu5g-2-8、どちらも最新リリース。このタブは既定でアイドルなワーカーを隠します（"2 workers hidden by filters"）。フィルターを外すと見えます。</figcaption></figure>

### Job の状態

```python
FINAL_STATES = ["COMPLETED", "FAILED", "TIMED_OUT"]
is_completed(s) -> s in ["COMPLETED", "FAILED", "TIMED_OUT", "CANCELLED"]
```

<div class="warn" markdown="1">
**この 2 つは `CANCELLED` の扱いが食い違っています。** `run_sync` はそれを含まないリストを確認し、`job.output()` はそれを含む関数でポーリングします。キャンセルがありうるなら `output()` を使ってください。これは 1.12 と 2.1 の話で、2.4 ではどちらも `CANCELLED` を最終状態とし、`JobError` を送出します。
</div>

### インフラの管理

| 分野 | 関数 |
|---|---|
| Pod | `create_pod`、`get_pods`、`get_pod`、`stop_pod`、`resume_pod`、`terminate_pod` |
| Endpoint | `create_endpoint`、`get_endpoints`、`update_endpoint_template` |
| Template | `create_template` |
| ハードウェア | `get_gpus`、`get_gpu` |
| アカウント | `get_user`、`update_user_settings` |
| Registry | `create_container_registry_auth`、`update_…`、`delete_…` |

`get_pods()` は身につけておく価値のある習慣です。今お金がかかっているものをすべて一覧できます。

### 2.x で変わったこと

`runpod` 2.0.0 は 2026-10-30 に、2.1.0 は 2026-11-03 に PyPI に公開されました。2026-11-05 にインストール済みの 2.1.0 のソースを読んで 1.12.0 と比較し、`get_gpus`、`get_gpu`、`get_endpoints`、`get_pods` を実際のアカウントに対して読み取り専用で呼び出しました。2.x では何も作成していません。

| | 1.12.0 | 2.1.0 |
|---|---|---|
| `Endpoint`、`Job`、`AsyncioEndpoint` | | 変更なし。`runpod/endpoint/` パッケージは同一 |
| Pod、template、endpoint、GPU の呼び出し | GraphQL | `https://api.runpod.io/v2` 上の REST。`/v2/pods`、`/v2/templates`、`/v2/serverless`、`/v2/catalog/gpus`。`get_user` と `update_container_registry_auth` は GraphQL のまま |
| `get_gpus()` の 1 項目 | `id`、`displayName`、`memoryInGb` | `id`、`name`、`memory`、`price`、`maxCount`、`pool`、… |
| `get_endpoints()` の 1 項目 | GraphQL のフィールド | `gpu.pools`、`workers.min` / `max` / `idleTimeout`、`"OFF"` または `"FLASHBOOT"` を取る `flashboot`、`requestUrls` |
| Pod | `desiredStatus`、`imageName`、`costPerHr`、`uptimeSeconds`、`runtime.ports[].publicPort` | `status`、`image`、`cost`、`runtime.uptime`、`runtime.ports[].public`。2.1.0 の CLI 自身のコードから。取得できる Pod はなかった |
| CPU Pod の `create_pod` | 指定どおりに送信 | `<flavor>-<vCPU>-<memory>` 形式の `instance_id` が必要。network volume なしの `volume_mount_path`、`support_public_ip`、`country_code`、`min_download`、`min_upload` は何かを送信する前に拒否 |
| `create_endpoint` | `gpu_ids` をそのまま GraphQL に渡す | `gpu_ids` 内の `-<type>` の項目は `gpu.excludedTypes` になる |
| `runpod` コマンド | 後述の click CLI | 新しい CLI の `rp` で、`runpod` はエイリアス：`catalog`、`endpoint`、`flash`、`pod`、`volume`、`secret`、`registry`、`logs`、`ssh`、`login`、`update`。`runpod project` と `runpod exec` はなくなった |
| User-Agent | `RunPod-Python-SDK/1.12.0 …` | 同じ形式で `2.1.0`。agent の検出は変更なし |

<div class="warn" markdown="1">
**1.x 向けに書いたコードは 2.x で黙って失敗することがあります。** Pod にはもう `desiredStatus` がないため、`p.get("desiredStatus") == "RUNNING"` のようなフィルタは何も返さず、それに基づくガードは機能しなくなります。このため Pod のラボは 2026-11-24 まで `runpod~=1.12.0` に固定していましたが、その後 2.4.0 に移植して再実行しました（[#126](https://github.com/litkhai/notes-on-runpod/issues/126)）。
</div>

SDK は `api.runpod.io` 上の `/v2` パス、つまり REST v2 を使います（[仕様](https://api.runpod.io/v2/openapi.json)）。`https://rest.runpod.io/v1` の REST v1 は 2026-11-15 に廃止され、ホストはもう名前解決できません（2026-11-24 確認、[#101](https://github.com/litkhai/notes-on-runpod/issues/101)）。

上流の `CHANGELOG.md` は 2.0.0 のノートを、日付 2026-10-28 の 2 つ目の `2.1.0` セクションとしてラベル付けしています。GitHub リリースの `v2.0.0` はそのノートを `2.0.0` として載せており、PyPI とタグも 2.0.0 が 2026-10-30 であることで一致しています。

### 2.1 から 2.4 へ

2.2.0 は 2026-11-09、2.3.0 は 2026-11-17、2.4.0 は 2026-11-20 に PyPI に公開されました。2026-11-25 に 2.4.0 の wheel を読み、2.1.0 と比較しました（[#134](https://github.com/litkhai/notes-on-runpod/issues/134)）。`JobError` の 2 行はスタブのクライアントで実行して確認し、それ以外は呼び出していません。

| | 2.4.0 |
|---|---|
| 失敗した job | `run_sync` と `job.output()` は `FAILED`、`TIMED_OUT`、`CANCELLED` で `runpod.error.JobError`（`job_id`、`status`、`error`）を送出します。2.1 は `None` を返していました。`FAILED` を返すスタブで `run_sync` を呼ぶと `JobError: job j1 FAILED: boom`。`None` を確認していたコードには `try` が必要です |
| `CANCELLED` | `run_sync` と `job.output()` では最終状態です。`stream()` は違います（「2.4.0 で再確認」を参照）。2.4.1 で修正（下記） |
| 認証プロファイル | `RUNPOD_PROFILE` が `~/.runpod/config.toml` のプロファイルを選びます（`rp login --profile NAME` で保存）。未設定なら `default` |
| ホスト | `RUNPOD_ENDPOINT_BASE_URL` に加えて `RUNPOD_CONSOLE_URL` と `RUNPOD_PROXY_DOMAIN` が追加され、呼び出しのたびに読まれます |
| network volume のファイル | S3 互換 API による再開可能なアップロードとダウンロードが新設されました。64 MiB 超は multipart、再開用の状態は `~/.runpod/transfers` |
| User-Agent | 呼び出しに `Integration/<name>` を付けられます。`runpod.apps` ランタイムは `Integration/apps` を送ります |

### 2.4.0 で再確認

このページの残りは 1.11.0 と 1.12.0 で読んだ内容です。2026-11-27 に、その一つひとつを現行リリース 2.4.0 の wheel のソースと照合しました（[#166](https://github.com/litkhai/notes-on-runpod/issues/166)）。下表は成り立たなくなった点、または最初から誤っていた点で、それ以外は今も成り立ちます。ソースを読んだだけで、この表の内容は実行していません。

| 本文の記述 | 2.4.0 |
|---|---|
| 2.4 では `CANCELLED` は最終状態 | `run_sync` と `job.output()` だけです。`job.stream()` と非同期の `stream()` は今も `COMPLETED`・`FAILED`・`TIMED_OUT` でしか止まらないので、キャンセルされた job ではポーリングを続けます。2.4.1 で修正（下記） |
| `RUNPOD_API_BASE_URL` は GraphQL のコントロールプレーンの向き先 | すべての REST v2 呼び出しのベースでもあります：Pod、テンプレート、Serverless、カタログ、レジストリ |
| インフラ関数 | 名前は同じです。`resume_pod(..., gpu_count=…)` は `ValueError` を送出し、`stop_pod` と `terminate_pod` は `api_key` を受け取りません。`update_user_settings` とレジストリ認証情報の作成・削除は REST v2 を呼びます。REST 呼び出しは 429 で再試行します：3 回、待ちは最大 60 秒、タイムアウト 30 秒 |
| `get_pods()` は課金中のものをすべて返す | `GET /v2/pods` を 1 回：最初のページだけ |
| クライアントのすべての呼び出しに User-Agent が付く | コントロールプレーンの呼び出しだけです。`Endpoint`・`Job`・`AsyncioEndpoint` は HTTP ライブラリの既定値を送ります。1.12 も同じでした |
| worker の通信には印が付かない | 付きます。worker の HTTP セッションは agent の接尾辞付きの SDK User-Agent を送ります。1.12 も同じでした |
| 入力がすでに `{"input": …}` でなければ包む | `{"input": {}}` はもう一度包まれ、`AsyncioEndpoint.run` は常に包みます。1.12 も同じでした。2.4.1 で修正（下記） |
| ホストは呼び出しごとに読む | `Endpoint` と `Job` は `RUNPOD_ENDPOINT_BASE_URL` を `import runpod` のときに一度だけ読みます |
| CLI から `project` と `exec` が消えた | `config` も消えました |

### 2.4.0 から 2.4.1 へ

2.4.1 は 2026-12-01 に PyPI に公開されました。2026-12-07 に 2.4.1 の wheel を読み、2.4.0 と比較しました（[#172](https://github.com/litkhai/notes-on-runpod/issues/172)）。このときはソースを読んだだけで、2026-12-10 に実行しました（下記）。`api/`、User-Agent のコード、ホスト設定は変わっていません。

| | 2.4.1 |
|---|---|
| `CANCELLED` | どこでも最終状態です。両クライアントの `stream()` はここで止まり、`stream` キーのない最終レスポンスでも失敗しなくなりました |
| 入力の包み方 | `run`・`run_sync`・`AsyncioEndpoint.run` とも `input` キーがないときだけ包みます。`{"input": {}}` はそのまま送られます。`{"input": None}` のような falsy な値も包まれなくなりました |
| `run_sync(timeout=…)` | POST とポーリングを合わせた 1 つの実時間の予算です。それを過ぎて届いた結果は `TimeoutError` になります |
| `job.output(timeout>0)` | 経過時間で数え、状態リクエスト 1 回は最大 10 秒です。非同期の `output()` は既定値 `0` で例外を出さず、同期版と同じく今ある結果を返します |
| 再試行 | クライアントの再試行アダプター（5 回、back-off 1、408 と 429）が `https://` にも付くようになりました。2.4.0 では `http://` だけで、本番の呼び出しは再試行されませんでした |
| CLI の SSH | `rp ssh` は Pod のホスト鍵を `~/.runpod/known_hosts` に固定し、変わった鍵を拒否します。以前は何でも受け入れていました |

**2026-12-10 の実行**（[#196](https://github.com/litkhai/notes-on-runpod/issues/196)）：2.4.0 と 2.4.1 のクライアントから同じ呼び出しを行いました。エンドポイントはラボ 06 のプローブ worker を 2.4.1 で動かす CPU エンドポイントです。結果は `sdk/results/client_2.4.0_vs_2.4.1.json`。

| 呼び出し | 2.4.0 | 2.4.1 |
|---|---|---|
| `https://` のリトライ | なし（`max_retries` 0） | 5 回、`http://` と同じ |
| 投入 6 秒後にキャンセルしたジョブで `job.stream()` | 75 秒後もポーリングを継続 | すぐに終了、チャンクなし |
| 20 秒のジョブで `job.output(timeout=4)` | 5.6 秒後に `TimeoutError` | 4.5 秒後に `TimeoutError` |
| 20 秒のジョブで `run_sync(…, timeout=5)` | 5.0 秒後に `requests` の `ReadTimeout` | 同じ、`TimeoutError` ではない |
| `{"input": {…}}` を渡す | そのまま送信 | そのまま送信 |

- **ジョブがタイムアウトを超えると、`run_sync` は今も `requests.exceptions.ReadTimeout` を出します。** `/runsync` の POST が結果を待つため、ポーリングの予算より先に HTTP の読み取りがタイムアウトします。両方を捕捉してください。
- 未確認：空の dict の `{"input": {}}`（プローブでは `{}` と区別できない）と `AsyncioEndpoint`。キャンセルしたジョブは、キャンセルまでにチャンクを 1 つも出していませんでした。

### 2.4.1 から 2.5.0 へ

2.5.0 は 2026-12-11 に PyPI に公開されました。Python 3.11 以上が必要で、CLI コマンドが増えました。`endpoint/runner.py` は 2.4.1 と型注釈しか違いません。2026-12-14 に実行しました（[#198](https://github.com/litkhai/notes-on-runpod/issues/198)）。結果は `sdk/results/client_2.5.0.json`。

| | 2.5.0 |
|---|---|
| 2026-12-10 のクライアント呼び出し | 2.4.1 と同じ：`https://` のリトライ、`CANCELLED` で `stream()` が終了、`{"input": …}` はそのまま送信、`run_sync(timeout=5)` は `requests` の `ReadTimeout` |
| 20 秒のジョブで `job.output(timeout=4)` | 約 35 秒後に `ConnectionError`、6 回すべて。**同じ日に 2.4.1 も同じでした**。2026-12-10 には 2.4.1 が 4.5 秒で `TimeoutError`。2.5.0 の変更ではなく、原因は下記 |
| `rp template list` | GraphQL 権限のないキーで動作 |
| `rp datacenter list`、`rp account` | GraphQL 権限のないキーでは `Unauthorized`：どちらも GraphQL を呼びます（`rp_cli/datacenter.py` と `rp_cli/user.py` の `run_graphql_query`） |

**`job.output(timeout)` が約 35 秒かかる理由**（[#207](https://github.com/litkhai/notes-on-runpod/issues/207)）。ステータスのポーリングが、サーバーの応答時間より少ない予算を残して始まると、リクエストのタイムアウトはその小さな残りになり、読み取りがタイムアウトします。クライアントのリトライアダプター `Retry(total=5, backoff_factor=1)` は GET の読み取りタイムアウトをリトライします。同じ短いタイムアウトでさらに 5 回、間に 0、2、4、8、16 秒のバックオフを挟みます。その後 `requests` が出すのは `TimeoutError` ではなく `ConnectionError`（`MaxRetryError` → `ReadTimeoutError` から）で、予算より約 30 秒遅れます。最後のポーリングが期限に対してどこに来るかで決まるため、同じ呼び出しが 2026-12-10 には 4.5 秒で `TimeoutError` を出しました。

2026-12-14 にアカウントなしで再現しました：`sdk/repro/output_timeout_retry.py` をローカルの `/status` サーバーに向け、タグ v2.4.1 と v2.5.0 の `runner.py`・`helpers.py`、`requests` 2.34.2、`urllib3` 2.8.0 で実行。応答に 0.3 秒かかると両バージョンとも 34.4 秒後にその `ConnectionError` を出し、最後のポーリングでステータス要求が 6 回出ました。0.02 秒と 0.6 秒ではどちらも 4.0 秒で `TimeoutError`。結果は `sdk/results/output_timeout_retry.json`。2026-12-15 に upstream へ [runpod/runpod-python#825](https://github.com/runpod/runpod-python/issues/825) として報告しました。2026-12-15 に実際のエンドポイントで再実行しました（[#216](https://github.com/litkhai/notes-on-runpod/issues/216)）：一時的な CPU エンドポイント（`cpu3c`、vCPU 2、終了後に削除）でジョブを 1 つ実行させたまま、`sdk/repro/output_timeout_real.py` で `output(timeout=T)` を T 3.0–4.3 秒で呼び出しました。クライアントからのステータス要求の往復 0.29–0.65 秒、Python 3.15.2、`urllib3` 2.8.1。2.4.1 は T 4.00–4.15 で 34.5–35.3 秒後、2.5.0 は T 4.05–4.20 と 4.30 で 34.7–35.4 秒後に `ConnectionError` を出しました。いずれも最後のポーリングは往復より短い 0.07–0.21 秒を残して送られ、6 回送信されました。他の T はすべて予算から 0.34 秒以内に `TimeoutError`。結果は `sdk/results/output_timeout_real_T*.json`。`TimeoutError` に加えて `requests.exceptions.ConnectionError` も捕捉し、予算より約 30 秒長くかかりうると見てください。

ラボは `runpod~=2.4.0` のままで、この範囲は 2.5.0 を選びません。

### REST v1 から v2 へ

REST API を直接呼ぶラボは 2026-11-24 に REST v2 へ移行しました（[#101](https://github.com/litkhai/notes-on-runpod/issues/101)）。`rest.runpod.io` の REST v1 は 2026-11-15 に廃止され、ホストはもう名前解決できません。以下のフィールド名は [v2 仕様](https://api.runpod.io/v2/openapi.json)（75 パス、2026-11-24 確認）に基づきます。

| 項目 | REST v1 | REST v2 |
|---|---|---|
| ベース | `https://rest.runpod.io/v1` | `https://api.runpod.io/v2` |
| Serverless | `/endpoints` | `/serverless` |
| network volume | `/networkvolumes`、`dataCenterId` | `/network-volumes`、`dataCenter` |
| 起動・停止・再起動 | `POST /pods/{id}/start` … | `POST /pods/{id}/action` に `{"action": …}` |
| 一覧 | JSON 配列 | `{"pods": […], "pagination": …}`、1 ページ最大 1000 |
| Pod のコンピュート | `gpuTypeIds` のリスト、`gpuCount`、`cpuFlavorIds`、`vcpuCount` | `gpu: {id, count}`（1 種類）または `cpu: {id, vcpuCount}` |
| Pod のディスク | `containerDiskInGb`、`volumeInGb`、`networkVolumeId` | `disk`、`mounts.persistent`、`mounts.network[]`。`persistent` は CPU Pod で、また `network` と併用すると拒否 |
| SSH | 常に設定 | `startSsh: true` のときだけ。Pod は `ssh.direct.command` を返す |
| Serverless の GPU | `gpuTypeIds`、順番に試行 | `gpu.pools`（例 `ADA_24`）と `gpu.excludedTypes`、順序なし |
| Serverless のワーカー | `workersMin`、`workersMax`、`idleTimeout` | `workers: {min, max, idleTimeout}`。`type` と `scaling` は必須 |
| FlashBoot | `true` / `false` | `OFF`、`FLASHBOOT`、`PRIORITY_FLASHBOOT`。既定は `OFF` |
| endpoint の課金 | `/billing/endpoints?endpointId=` | `/billing/serverless?serverlessId=` |

**確認したこと（無料の読み取りのみ）：** すべての一覧と `GET /serverless/{id}`、`GET /billing/serverless`、GPU と CPU のカタログ、`pod/02`–`04` の `status` と `serverless/03` の `deploy.py --dry-run` を、読み取り専用の scoped キーで実行しました。そのキーで書き込むと `403 this API key does not grant tags:write` が返りました。作成・起動・削除は再実行していないため、各ラボの「検証済み」の記述は v1 での実行のままです。

**Runpod プラグインとの比較。** Runpod Claude Code プラグイン 2.2.1 には `/runpod:migrate` があります。このマシンの `claude` CLI はログインしていなかったため、別のエージェントがプラグインの `runpod-migrate` スキルを、API にアクセスせずクリーンな worktree 上でたどりました。パス、リクエストボディ、一覧の形、`startSsh` は両者で一致しました。

- **プラグインのほうが呼び出し箇所を多く見つけました。** `flashboot_alternate.py` と `stock_create_probe.py` は別スクリプトの API ヘルパーを使っているため手作業では漏れ、`active.py` は `min` と一緒に `workers.max` と `idleTimeout` も送り直すようになりました。どちらもプラグインの結果から取り入れました。
- **スキャナーは f-string のパス 2 か所**（`/pods/{id}/{action}`）を見落とし、どちらもコードを読んで見つけました。
- **v2 にフィールドがない 2 つのスクリプト**（`supportPublicIp`、マシン id）を v1 に残しました。それはもう動かないため、ここでは v2 に移し、v2 にない値はそのまま記録します。
- **実行時にカタログからプールを決め**、除外リストで v1 の GPU の集合を正確に保ちます。ここではカタログを 1 回読んでプールを固定したため、各プールの他のカードも許可されます。
- **`timeout: 600000` を記憶に頼って設定しました。** ここでは仕様の既定値（300000 ms）のままです。
- **文書は編集しませんでした**——スキャナーは Markdown を対象外にします。文書は手作業で直しました。

### SDK の向き先を変える

| 変数 | デフォルト | 使用箇所 |
|---|---|---|
| `RUNPOD_ENDPOINT_BASE_URL` | `https://api.runpod.ai/v2` | `Endpoint` / `Job` |
| `RUNPOD_API_BASE_URL` | `https://api.runpod.io` | GraphQL コントロールプレーン |

`RUNPOD_UA_INTEGRATION` は User-Agent に `Integration/<value>` を付け加えます。

### SDK はどの AI agent が操作しているかを報告する

クライアントの呼び出しにはすべて User-Agent が付き、SDK は環境を調べてコーディング agent がキーボードの前にいるかどうかを判定します。このリポジトリから Claude Code 上で実行した結果：

```python
>>> from runpod import agent, user_agent
>>> agent.detect()
'claude-code'
>>> user_agent.USER_AGENT
'RunPod-Python-SDK/1.12.0 (Darwin 25.6.0; arm64) Language/Python 3.11.14 (via claude-code)'
```

きっかけは `CLAUDECODE=1` でした。レジストリは 21 種類のハーネス（Claude Code、Codex、Cursor、Gemini CLI、Copilot、Cline、Zed、Replit など）をカバーしており、ツール間で識別子が一致するよう [Hugging Face's public agent-harnesses list](https://github.com/huggingface/huggingface.js/blob/main/packages/tasks/src/agent-harnesses.ts) を反映しています。どのツールも `AI_AGENT` で自己申告できます。値はサニタイズされ 64 文字に制限されるため、ヘッダを偽造することはできません。単独の `AGENT` は意図的に無視されます。CI ではありふれすぎていて意味をなさないためです。

<div class="note" markdown="1">
**クライアント側のみです。** worker 自身の HTTP 経路はこれを使わないため、実行中の worker の中からのトラフィックにはタグが付きません。帰属が記録されるのは自分のマシンからの呼び出しです。
</div>

### 同梱の `runpod` CLI

SDK をインストールすると `runpod` コマンドもインストールされます。**これは `runpodctl` ではありません**。`runpodctl` は Homebrew tap から入る別の Go バイナリです。

```
runpod config    runpod pod    runpod exec    runpod ssh    runpod project
```

`runpod project` は最も宣伝されていませんが、最も興味深いものです。`new` で worker の雛形を作り（`default` と `llama2` のテンプレート）、`start` で `runpod.toml` から開発用の Pod を立ち上げ、`deploy` でデプロイします。実際の GPU に対するホットリロードのループで、これらのラボで使うイメージビルドのサイクルとは別のワークフローです。

2.x では `runpod` コマンドは新しい `rp` CLI に置き換わっています。上の表を参照してください。

[リポジトリのリファレンス全体 →](https://github.com/litkhai/notes-on-runpod/blob/main/sdk/client.md)

</div>
