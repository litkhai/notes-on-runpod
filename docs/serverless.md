---
layout: default
title: Serverless
permalink: /serverless/
---

# Serverless

<div class="lang" data-lang="en" markdown="1">

## English

Runpod Serverless runs your code as an autoscaling HTTP endpoint. Workers start when a request arrives, process the job, and shut down. You are billed only for execution time.

### Labs

| Lab | Status | Contents |
|---|---|---|
| [01-hello-worker](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/01-hello-worker) | Ready | handler → local test → Docker image → deploy |
| [02-llm-chat](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/02-llm-chat) | Ready | Small instruct model from GitHub, weights from Runpod's cached-model store |
| [03-vllm-endpoint](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/03-vllm-endpoint) | Run 2026-11-05 | Prebuilt `worker-vllm` image deployed from a script, OpenAI SDK client |
| [04-load-balancer](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/04-load-balancer) | Run 2026-11-07; created over REST v2 2026-11-26 | HTTP-server worker on a load-balancing endpoint, latency against a queue endpoint |
| [05-bulk-requests](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/05-bulk-requests) | Run 2026-11-07 | Bulk Requests: batches on a dedicated worker, checked against billing |
| [06-autoscaling](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/06-autoscaling) | Run 2026-11-07 | Queue delay vs request count scalers, per-worker concurrency |
| [07-streaming](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/07-streaming) | Run 2026-11-07 | `/stream` chunk latency, the cost of each `yield`, `/runsync` with a generator |
| [08-job-lifecycle](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/08-job-lifecycle) | Run 2026-11-07 | Every way a job ends: failed, cancelled, timed out, expired, purged, retried |
| [09-active-workers](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/09-active-workers) | Run 2026-11-07 | One active worker for an hour: cold starts and billing |
| [10-flash](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/10-flash) | Run 2026-11-07 | Flash (`runpod` 2.x, `rp flash`): a decorated function deployed without a Dockerfile |
| [11-hub](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/11-hub) | Run 2026-11-07 | One-click Faster Whisper from the Hub: what the console creates, cold and warm calls |

### Where the model lives

Four options. The third is the usual answer; the fourth arrived in SDK 1.12.

| Where | Cold start | Image size | Download billed? |
|---|---|---|---|
| Downloaded at runtime | Slow, every new worker | Small | **Yes** |
| Baked into the image | Fast | Huge | No, but builds and pulls are slow |
| **Runpod cached model** | Seconds | Small | **No** |
| **`VolumeCache`** (SDK 1.12+) | Seconds after the first | Small | No — a network volume you pay for |

Put a Hugging Face ID in the endpoint's **Model** field and Runpod caches the weights on the host at `/runpod-volume/huggingface-cache/hub`, shared across workers there. Code stays in Git, weights stay out of it — the two compose rather than compete.

Why weights are the cold-start problem, and the general levers behind these four options — keep weights out of the image, mmap with `safetensors`, a warm host cache, snapshot restore — are in [GPU & LLM Basics → Operations]({{ '/readings/gpu-llm-basics/#operations' | relative_url }}).

<figure class="shot"><a href="{{ '/assets/img/serverless/edit-model-field.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/edit-model-field.webp' | relative_url }}" alt="Edit endpoint form: the Model field with a Hugging Face URL pinned to a revision" loading="lazy" width="1400" height="998"></a><figcaption>Edit endpoint → <strong>Model</strong> (02-llm-chat): a Hugging Face link, pinned to a revision after the colon. The field has no API equivalent. Below it, the form now warns when no Hugging Face token is set.</figcaption></figure>

**Measured with the 7B vLLM endpoint (C32, 2026-11-07).** With the Model field set, four cold starts had no weight-download step at all — the shards loaded from the host cache in 5–46 s, where every earlier cold start of the same image had downloaded them first (9.6–55.9 s). A container is still created and vLLM still restarts on every cold start, so `delayTime` fell to 86–130 s rather than to zero ([FINDINGS](https://github.com/litkhai/notes-on-runpod/blob/main/inference-characterization/FINDINGS.md)).

A network volume did not help: with the weights on `/runpod-volume`, cold starts took 138–195 s, longer than downloading every time ([Storage → model weights]({{ '/readings/storage/#model-weights' | relative_url }}), C35).

<div class="warn" markdown="1">
The handler has to be written for it. `HF_HUB_OFFLINE` is read when `huggingface_hub` is imported, so setting it after importing `transformers` silently does nothing — and you would be downloading on the clock while believing you were serving from cache.
</div>

### Core concepts

**Handler** — a function taking a `job` dict and returning any JSON-serializable value. `job["input"]` holds the caller's payload. `runpod.serverless.start({"handler": handler})` hands control to the SDK, which polls the job queue and invokes your handler per job.

**Cold start** — a request arriving with no warm worker must pull the image and start the container first. This is why model loading belongs at module scope, not inside the handler: module scope runs once per worker, the handler runs once per request.

**FlashBoot** — in REST v2 a mode, not a switch: `OFF` (the spec default), `FLASHBOOT`, which resumes a paused worker when one is free, or `PRIORITY_FLASHBOOT`, which the console describes as loading workers onto idle GPUs ahead of time. `PRIORITY_FLASHBOOT` is refused on create and on update for GPU and CPU endpoints alike — `400 Priority FlashBoot is enabled by Runpod sales` (2026-11-24, [#119](https://github.com/litkhai/notes-on-runpod/issues/119)) — so it was not measured.

**Endpoint API**

| Route | Behaviour |
|---|---|
| `POST /run` | Async — returns a job `id`, poll `/status/{id}` |
| `POST /runsync` | Sync — blocks and returns the output. Best for short jobs |
| `GET /status/{id}` | Job status and result |

Base URL is `https://api.runpod.ai/v2/{ENDPOINT_ID}`, authenticated with `Authorization: Bearer $RUNPOD_API_KEY`.

<figure class="shot"><a href="{{ '/assets/img/serverless/endpoint-quick-start.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/endpoint-quick-start.webp' | relative_url }}" alt="Endpoint Overview tab with the Quick start cURL for /runsync" loading="lazy" width="1400" height="998"></a><figcaption>Endpoint Overview (02-llm-chat): the Quick start builds the same <code>/runsync</code> call on <code>https://api.runpod.ai/v2/{ENDPOINT_ID}</code>, and the panel below shows the repo, branch and model the endpoint was built from.</figcaption></figure>

### Lab 01 — hello worker

```bash
cd serverless/01-hello-worker
uv venv --python 3.11 .venv
uv pip install --python .venv/bin/python -r requirements.txt

.venv/bin/python handler.py                 # runs test_input.json once
.venv/bin/python handler.py --rp_serve_api  # local API on :8000
```

The local API server returns exactly the shape the deployed endpoint does:

```json
{"id":"test-1bec00ea-…","status":"COMPLETED",
 "output":{"greeting":"Hello, Kee Hoon!","worker_id":"local"}}
```

<figure class="shot"><a href="{{ '/assets/img/serverless/hello-world-request.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/hello-world-request.webp' | relative_url }}" alt="Requests tab of 01-hello-world with a COMPLETED job" loading="lazy" width="1400" height="998"></a><figcaption>The same handler deployed as 01-hello-world and called from the endpoint's Requests tab, 2026-11-07: same shape, with <code>delayTime</code> 3385 ms while a CPU worker started and <code>executionTime</code> 140 ms.</figcaption></figure>

Then build — note the platform flag:

```bash
docker build --platform linux/amd64 -t <user>/hello-worker:v1.0.0 .
```

<div class="warn" markdown="1">
`--platform linux/amd64` is mandatory on Apple Silicon. Runpod workers are amd64, and an arm64 image fails to start with no useful log output.

Avoid `:latest`. Runpod caches images, so a mutable tag can leave workers serving the previous build with no obvious sign.
</div>

### Deploying from GitHub

Runpod can clone the repo, build the image itself and host it in its own registry — no Docker Hub account and no emulated builds. For this repo, set **Dockerfile Path** to `/serverless/01-hello-worker/Dockerfile`, since each lab lives in its own directory.

<div class="warn" markdown="1">
**Set the Build context, and save it before triggering a build.** Runpod defaults the context to the repo root and the main form only asks for a Dockerfile path, so `COPY handler.py .` fails with `"/handler.py": not found`. The failed build log shows the context as the last positional argument:

```
docker buildx build --file /app/<id>/temp/serverless/01-hello-worker/Dockerfile \
                    /app/<id>/temp          <- context
```

**Advanced settings → Build context** = `/serverless/01-hello-worker` fixes it — verified by a successful build. The trap is ordering: a build kicked off by a `git push` while the save is still in flight uses the old config and fails identically, which makes the field look broken.

This keeps each lab self-contained, matching Runpod's own repos — `runpod-workers/*` put one worker per repo with the Dockerfile at the root, and the `runpod/containers` monorepo sets `context = "official-templates/<name>"` per bake target. Nothing in the org uses root-relative `COPY` paths.
</div>

<figure class="shot"><a href="{{ '/assets/img/serverless/edit-build-context.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/edit-build-context.webp' | relative_url }}" alt="Repository configuration with Branch, Dockerfile path and Build context" loading="lazy" width="1400" height="998"></a><figcaption>Where the field lives when you edit an existing endpoint: <strong>Repository configuration → Build context</strong>, next to the branch and Dockerfile path (02-llm-chat).</figcaption></figure>

<div class="note" markdown="1">
**Redeploy: docs and observation disagree.** The docs say changes "won't automatically be pushed to your endpoint" and that a **GitHub release** is required. In practice every push to the connected branch triggers a build: 02-llm-chat had 24 releases by 2026-11-07, one for each merge to `main`, including merges that changed no file of the worker (screenshot below). Expect a rebuild, and a new release on the endpoint, on every merge. Earlier builds can be rolled back from the Builds tab.

*"Could not find runpod.serverless.start() in your repo"* can be a false negative on a new repository — the check relies on GitHub's code search index, which lags. Only the Dockerfile check gates deployment.
</div>

<figure class="shot"><a href="{{ '/assets/img/serverless/github-releases.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/github-releases.webp' | relative_url }}" alt="Releases tab of 02-llm-chat: one release per merge to main" loading="lazy" width="1400" height="998"></a><figcaption>Releases (02-llm-chat), 2026-11-07: release #24 is the merge of PR #51, which changed only <code>inference-characterization/</code> files.</figcaption></figure>

**After a repository rename** ([#210](https://github.com/litkhai/notes-on-runpod/issues/210)). The connection follows the repository, not its name. `litkhai/runpod-hols` became `litkhai/notes-on-runpod` on 2026-12-14; both endpoints built the rename merge and the next one and rolled them out. The build image switched from `litkhai-runpod-hols-main-…` to `litkhai-notes-on-runpod-main-…` at the rename commit itself (`GET /v2/serverless/{id}/builds`). The endpoint's **GitHub repository** field still shows, and links to, the old name, which GitHub redirects. Nothing needed reconnecting. Read on 2026-12-14; nothing was changed in the console.

<figure class="shot"><a href="{{ '/assets/img/serverless/rename-repo-field.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/rename-repo-field.webp' | relative_url }}" alt="Endpoint details of 02-llm-chat: GitHub repository still litkhai/runpod-hols" loading="lazy" width="1568" height="124"></a><figcaption>02-llm-chat, 2026-12-14, after the rename: the <strong>GitHub repository</strong> field keeps the old name.</figcaption></figure>

<figure class="shot"><a href="{{ '/assets/img/serverless/rename-builds.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/rename-builds.webp' | relative_url }}" alt="Builds tab of 02-llm-chat: the rename merge and the next one built from main" loading="lazy" width="1254" height="411"></a><figcaption>Builds (02-llm-chat), same day: the rename merge and the next merge both built, the latest active.</figcaption></figure>

### Measured on a live endpoint

Lab 01 deployed from GitHub, CPU workers, `workers_min = 0`:

| Request | `delayTime` | `executionTime` |
|---|---|---|
| First (cold) | 3,704 ms | 222 ms |
| Warm | 776–806 ms | 194–217 ms |
| First (cold), SDK 2.4.0 (2026-11-25) | 2,285 ms | 145 ms |
| Warm, SDK 2.4.0 | 92–95 ms | 137–140 ms |

`delayTime` is queue plus worker startup, `executionTime` is the handler. The handler is a rounding error — almost all of the first request is cold start, which is exactly what `workers_min = 0` buys you in cost and pays for in latency.

<figure class="shot"><a href="{{ '/assets/img/serverless/hello-world-metrics.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/hello-world-metrics.webp' | relative_url }}" alt="Metrics tab of 01-hello-world: 7 requests completed, execution time chart" loading="lazy" width="1400" height="998"></a><figcaption>Re-run 2026-11-07, seven requests: cold starts showed <code>delayTime</code> 4,755 and 3,092 ms (two workers came up), warm ones 620–845 ms — the same shape as the table. The Metrics tab plots it per request.</figcaption></figure>

<div class="warn" markdown="1">
**`{"input": {}}` never returns.** An empty input object hung for 90 seconds with a zero-byte response and `retries: 1`, reproducibly. It is not a handler bug — `{"input": {"other": 1}}` takes the identical default path and returns immediately. Always send at least one key.

**`/runsync` can return `IN_PROGRESS`.** It is not guaranteed to return `COMPLETED` with an `output`; be ready to poll `/status/{id}`.
</div>

### Endpoint metrics over the API

REST v2 returns the series behind the console's **Metrics** tab, and each endpoint's workers, builds and releases. Every call needs only `serverless:read`. Read on 2026-11-24 for `01-hello-world` and `02-llm-chat` ([#104](https://github.com/litkhai/notes-on-runpod/issues/104)).

| Call | Returns |
|---|---|
| `GET /v2/serverless/{id}/metrics/requests` | Per bucket: requests, completed, failed, retries, and `delayTimeMs` / `executionTimeMs` as min, max, p70–p98 and total |
| `…/metrics/cold-starts` | Per bucket: count and `durationMs` percentiles |
| `…/metrics/workers` | Per bucket: idle, initializing, running, throttled, unhealthy |
| `GET /v2/serverless/{id}/workers` | Current workers with data center, GPU type, image and endpoint version, plus a count by status |
| `…/builds`, `…/builds/{buildId}` | GitHub builds: commit, branch, image, timestamps |
| `…/releases` | Each endpoint version with a field-by-field `diff` and the build behind it |

`interval` is one of `1m`, `5m`, `15m`, `30m`, `1h`, `6h`, `12h`, `1d` (`day` is a 422). The window defaults to the last 24 hours and reaches back 90 days.

**The numbers match the console.** For `01-hello-world` on 2026-11-07 the API gave 77 requests, 77 completed, 17,044 ms total execution, and 11 cold starts totalling 29,146 ms. The Metrics tab over the same days shows 77 / 77, 17.04 s, 11 and 29.15 s.

<figure class="shot"><a href="{{ '/assets/img/serverless/metrics-tab-api-compare.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/metrics-tab-api-compare.webp' | relative_url }}" alt="Metrics tab of 01-hello-world, Nov 6 to Nov 9: 77 requests, 77 completed, execution time 17.04 s, cold start count 11" loading="lazy" width="1400" height="729"></a><figcaption>01-hello-world, Metrics tab, 2026-11-06 to 11-09. The same totals as <code>metrics/requests</code> and <code>metrics/cold-starts</code>.</figcaption></figure>

What did not work:

- **Worker logs need GraphQL access on the key.** `GET …/workers/{workerId}/logs` (Server-Sent Events) answered 403 *Access to the requested resource was denied* — not the scope message other refusals carry — for idle workers, for the worker running a job (one `01-hello-world` job, 2026-11-24) and for it again after the job completed. The same call with a temporary key holding REST *All resources* plus GraphQL Read / Write and `api.runpod.ai` returned 200 and streamed `system` lines (container create, image pull, `worker is ready`); with REST *All resources* alone it was 403 again. The spec lists only `serverless:read`. GraphQL Read only was not tried. `source=container` sent nothing within 12 s.
- **Build logs.** The builds description points to `…/builds/{buildId}/logs`; the path is not in the spec and returns 404.
- **Worker counts differ.** `/workers` listed five (four idle, one initializing) where the console's Workers tab showed two.

### Lab 02 — LLM chat deployed from GitHub

Lab 02 deploys `Qwen/Qwen2.5-1.5B-Instruct` from GitHub, with the weights in the endpoint's **Model** field. Everything below was run on 2026-10-11; [the lab README](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/02-llm-chat#what-was-run) has the full record.

**The cache is at the docs path.** The docs and the SDK name different locations, so the handler probes both and logs a `cache_probe` line. The docs path was populated: `/runpod-volume/huggingface-cache/hub/models--Qwen--Qwen2.5-1.5B-Instruct/snapshots/989aa79…`. `/runpod/cache` did not exist.

| Request (RTX A5000, idle timeout 5 s, FlashBoot off) | `delayTime` | `executionTime` |
|---|---|---|
| First prompt | 12,142 ms | 1,259 ms |
| Same prompt again | 126 ms | 846 ms |
| `messages` form | 133 ms | 305 ms |

The 12 s is container start, imports, a 2.37 s model load and the SDK's fitness checks. The image was already on the host — that pull happens right after a build.

<div class="warn" markdown="1">
**A 16 GB or 24 GB pool can hand you a Blackwell GPU.** The pools include `NVIDIA RTX PRO 6000 Blackwell Server Edition MIG 1g.24gb` slices (sm_120). A CUDA 12.6 torch stops at sm_90, so the worker logged `no kernel image is available for execution on the device`, then `Worker is unhealthy, exiting.` The same image had served fine on an RTX A5000. The fix is a CUDA 12.8 base, `pytorch/pytorch:2.9.1-cuda12.8-cudnn9-runtime`, plus a minimum CUDA version of 12.8 on the endpoint so older drivers are not picked. With that base the model loaded from cache in 1.49 s on the MIG slice. Since 2026-11-26 the lab uses `pytorch/pytorch:2.15.0-cuda13.2-cudnn9-runtime` and CUDA 13.2 on the endpoint: that day every GPU with Serverless capacity in these pools reported CUDA 13.2 only, and the image ran on an RTX A4500 ([#143](https://github.com/litkhai/notes-on-runpod/issues/143)).
</div>

<figure class="shot"><a href="{{ '/assets/img/serverless/edit-gpu-generations.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/edit-gpu-generations.webp' | relative_url }}" alt="GPU configuration split into Previous generation and Latest generation tabs" loading="lazy" width="1400" height="998"></a><figcaption>The console now separates the pools into <strong>Previous generation</strong> and <strong>Latest generation</strong> ("require a CUDA 12.8+ image"). 02-llm-chat has 16 GB and 24 GB ticked here and a 24 GB pool on the Latest tab, so the form warns "You selected GPUs from both generations" — the situation above.</figcaption></figure>

<div class="note" markdown="1">
**Pinning a MIG type needed GraphQL.** REST v1 rejected the MIG type in `gpuTypeIds`. The GraphQL `saveEndpoint` mutation takes a pool plus exclusions instead — `gpuIds: "AMPERE_24,-NVIDIA RTX A5000,-NVIDIA L4,-NVIDIA GeForce RTX 3090"` left only the MIG slice. REST v2 has the same shape, `gpu.pools` plus `gpu.excludedTypes` (spec read 2026-11-24, not re-run).

**Worker logs do not end.** `https://api.runpod.io/v2/serverless/{endpoint}/workers/{worker}/logs` answered as a stream that never closed, so a plain `curl` hangs. Give it a client timeout, such as `curl -m 20`, and read what arrived.
</div>

**Pass `top_p` only when sampling.** With `temperature: 0` the handler runs greedy decoding, where `top_p` has no effect. transformers 5 warns about a caller-set sampling flag that greedy decoding ignores, so the first handler logged `generation flags are not valid` on every greedy request. The handler now builds `temperature` and `top_p` only when `temperature` > 0. The rebuilt worker ran a `temperature: 0` request with no such warning between `Started.` and `Finished.`

### Lab 03 — vLLM endpoint

Lab 03 deploys Runpod's prebuilt `runpod/worker-v1-vllm:v2.33.0` with `Qwen/Qwen2.5-1.5B-Instruct` from a script, and calls it with the OpenAI SDK at `https://api.runpod.ai/v2/<endpoint>/openai/v1`. Run once on 2026-11-05 on an RTX 4090 with v2.30.2, FlashBoot on, and again on 2026-11-26 with v2.32.0 (vLLM 0.34.0): models listed after 129 s including the cold start, chat 1.0 s, first streamed token 0.65 s. On 2026-11-27 the Responses (`/openai/v1/responses`) and Anthropic Messages (`/openai/v1/messages`) routes both answered, plain and streamed, about 1 s each ([#162](https://github.com/litkhai/notes-on-runpod/issues/162)); [the lab README](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/03-vllm-endpoint) has the full record. On 2026-12-07 with v2.32.2: three cold starts of 114, 108 and 78 s on one RTX 4090 worker — the last with FlashBoot off — and about 60 ms once warm ([#174](https://github.com/litkhai/notes-on-runpod/issues/174)). On 2026-12-14 with v2.33.0 (vLLM 0.35.0): models after 253 s including the cold start, chat 1.1 s, and the Responses and Anthropic Messages routes answered again, plain and streamed ([#199](https://github.com/litkhai/notes-on-runpod/issues/199)).

| Once a worker was up | Result |
|---|---|
| `models.list()` | `['Qwen/Qwen2.5-1.5B-Instruct']` |
| Chat completion, 40+20 tokens | 1.6 s |
| Streamed completion | first token 0.76 s |

<div class="warn" markdown="1">
**The first cold start took 15 minutes, and vLLM was 77 seconds of it.** The worker log shows 3 min 52 s loading an image the host had cached, then `worker is ready` followed by 10 min 14 s with nothing logged before `create container`. The first request came back as **HTTP 520 after 7 min 12 s**; the job stayed queued and a retry was answered once the container was up. `/health` reported a ready worker during that gap, and three workers existed under `workersMax` 1. One run — the cause is not established.
</div>

<div class="note" markdown="1">
**Deleting the template can wait an hour and a half or more.** After the endpoint delete, `DELETE /templates/{id}` answered *"Template is still held by deleted endpoint …, which is pending cleanup"*. The message says *"within about 90 minutes"*; on 2026-11-05 one template was still refused at 86 minutes and deleted at 116, another deleted at 92. The lab's `teardown.py` keeps the id and asks you to rerun it.
</div>

**Re-run on REST v2, 2026-11-24** ([#123](https://github.com/litkhai/notes-on-runpod/issues/123)): the models list came back after 114 s including the cold start (479.8 s in November), chat in 1.6 s, first streamed token 0.77 s, and the template deleted together with the endpoint.

### Lab 04 — load-balancing endpoints

A load-balancing endpoint sends `https://<id>.api.runpod.ai/<path>` straight to a plain HTTP server in the worker — no handler, no queue, no runpod SDK. The platform polls the worker's `GET /ping` (204 while starting, 200 when ready) to decide where to route. It is created in the console, not the REST API (`POST /endpoints` has no type field), and it scales on request count only.

| 2026-11-07 | Load balancer | Queue (01-hello-world) |
|---|---|---|
| Cold request, total | 38.6 s, 34.0 s | 4.7 s, 5.1 s |
| Warm requests | **0.34–0.75 s** | 1.23–1.38 s |

<figure class="shot"><a href="{{ '/assets/img/serverless/lb-endpoint-overview.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/lb-endpoint-overview.webp' | relative_url }}" alt="Load balancer endpoint overview with the endpoint URL and the PORT and PORT_HEALTH contract" loading="lazy" width="1400" height="998"></a><figcaption>A load-balancing endpoint: one host per endpoint, a <strong>Test</strong> tab instead of Requests, and the worker contract spelled out — HTTP server on <code>PORT</code>, <code>/ping</code> on <code>PORT_HEALTH</code>.</figcaption></figure>

- **Warm calls are 2–4× faster** — no queue and no status round trip.
- **A cold call is held, then refused:** after 28–33 s it got HTTP 502, and a retry 5 s later succeeded. Nothing queues, so the client must retry.
- **The response is the app's own** — no `delayTime`, `executionTime` or `workerId`.

Use it for latency-sensitive HTTP APIs with a warm worker and a retrying client; keep the queue for long jobs and anything that must survive a scale-up from zero.

### Lab 05 — Bulk Requests

Queue endpoints now carry a **Bulk Requests** tab: submit an array of `/run`-shaped inputs to `POST /v2/<endpoint>/batch`, finalize it, and it runs "on dedicated workers" within 24 hours, "billed at a discounted rate" — the console banner says "up to 30% off".

| 2026-11-07, 01-hello-world (CPU) | Result |
|---|---|
| Two batches of 30 | Done 2–4 minutes after submission, all completed |
| Where | One dedicated worker per batch, requests one after another |
| Billed rate, batch-only hour | **USD 0.0000050/s — the same as ordinary requests** |
| Billed time | 45 s for 30 requests (1.5 s each) |

No rate discount showed on this CPU endpoint; the saving came from packing 30 requests onto one worker instead of paying start-up and idle time for each.

**On a GPU endpoint** (02-llm-chat pinned to RTX A5000, Qwen2.5-1.5B, 2026-11-07), 30 prompts as one batch ran on one worker in about three minutes (`delayTime` 93–133 s, 0.4–1.0 s each). Its billing hour came to **USD 0.000198/s against 0.000209/s** for ordinary and active-worker hours, 5% lower; that hour also held two minutes of an active worker and one cold job, and with those taken out at the ordinary rate the batch comes to about 8% off. Some discount, then, but nowhere near "up to 30%".

### Lab 06 — autoscaling and concurrency

Fifty 2-second jobs sent at once to a CPU endpoint with at most five workers, under each scaler type and with the worker's `concurrency_modifier` raised to 4:

| Scaler | Concurrency | Workers used | All done after |
|---|---|---|---|
| Queue delay, 4 s | 1 | 5, all within 2 s | 42.6 s |
| Request count, 25 | 1 | 2, one retired once the queue fell under 25 | 135.6 s |
| Request count, 25 | 4 | 2 | 36.0 s |

- **Queue delay** jumps to the cap as soon as requests wait; **request count** keeps one worker per N queued requests on the way down as well as up, so a long tail runs on one worker.
- **Concurrency is the cheaper scale-out** for I/O-bound handlers: the same two workers did the work almost four times faster.
- A one-job-at-a-time worker lost about 1.3 s fetching each next job, and every worker's first job paid about 3 s of start-up even when `/health` called it *idle*. `/health` itself trailed by about 20 s. On SDK 2.4.0 the gap between jobs fell to about 0.3 s (2.33 s per 2 s job against 3.34 s for a 1.12.0 control, 2026-11-25, [#138](https://github.com/litkhai/notes-on-runpod/issues/138)).

### Lab 07 — streaming

A generator handler with `return_aggregate_stream: True`, read through `/stream/<id>` (2026-11-07, CPU):

| | 20 chunks × 0.5 s | 200 chunks × 20 ms |
|---|---|---|
| First chunk, warm worker | 1.6–1.7 s | 0.95 s |
| First chunk, warm worker, SDK 2.4.0 (2026-11-25) | 0.95–1.06 s | 0.74–0.84 s |
| Chunk made → received, median | 0.31–0.37 s | 0.51–0.55 s |
| Handler time | 11.1 s for 10 s | **13.0–13.4 s for 4 s** |
| `/runsync` | All at once, 12.2 s | All at once, 14.9 s |

- `/stream` is a long poll: each call returns as soon as new chunks exist.
- **Each `yield` held the generator for about 45–55 ms** on 2026-11-07 and 11-25, and **25–110 ms depending on the host** across five CPU workers on 2026-12-10, the same on SDK 2.4.0 and 2.4.1 ([#196](https://github.com/litkhai/notes-on-runpod/issues/196)). A model yielding single tokens at 50 per second would be slowed to 15 or fewer at 45 ms — yield groups of tokens.
- `/runsync` and the final `/status` return the whole list only at the end; only `/stream` streams.

### Lab 08 — how jobs end

| Case | What `/status` showed (2026-11-07) |
|---|---|
| Handler raises | `FAILED`; `error` holds the full traceback, hostname and worker id |
| Handler returns `{"error": ...}` | `FAILED`; `error` is that string |
| `policy.executionTimeout` 5 s | `FAILED`, `"executionTimeout exceeded"`, after 12.4 s |
| `/cancel` while running / queued | `CANCELLED`; the call took ~21 s for a running job |
| `/retry` | Same id runs again; `/health` counts `retried` |
| `/purge-queue`, `policy.ttl` expiry | No final state — the job answers **404** |
| Long `/runsync` | Returns `IN_PROGRESS` and the id after ~90 s |
| Finished `/run` result | Readable ~30 min, then 404 |

A client should read `error` to tell the three kinds of `FAILED` apart, treat a 404 after a successful submit as a lost job, and fall back from `/runsync` to `/status` for anything near 90 s. Catch exceptions in the handler if callers should not see your tracebacks.

### Lab 09 — active workers

`workersMin` 1 keeps a worker running between requests. One active worker on the CPU endpoint of Lab 06, 17:00–18:00 KST, with a 1 s job every ten minutes:

| 2026-11-07, CPU 2 vCPU | Result |
|---|---|
| First job, 2 min after `workersMin` 1 | `delayTime` 4.4 s: the worker started only then |
| Next five jobs | One worker, `delayTime` 0.09 s |
| Job after `workersMin` 0 | New worker, `delayTime` 3.6 s |
| Billed for the active hour | 3,353 s, USD 0.01746 |
| Rate, active vs flex hours | **USD 0.0000052/s vs 0.0000050–0.0000052/s** |

No active-worker discount showed on this CPU endpoint. Six jobs that would have billed under a minute on flex billed nearly the whole hour, so keep a worker active only for steady traffic where every request needs a warm start.

**On a GPU endpoint** (02-llm-chat pinned to RTX A5000, 21:00–22:00 KST): every job, the first included, ran on the same warm worker with `delayTime` 0.12–0.14 s, against 11–29 s cold on flex. The active hour billed 3,419 s for USD 0.713 at **USD 0.0002085/s — the same as the flex hour (0.0002085/s)**. No active-worker discount here either; the hour cost ten times what six flex jobs did (USD 0.071).

### Lab 10 — Flash

Flash now ships inside the main SDK (`runpod` 2.x, CLI `rp`); the standalone `runpod-flash` package stopped receiving fixes on 2026-10-29. A function decorated with `@app.queue(cpu="cpu3c-2-4", dependencies=["numpy"])` became an ordinary queue endpoint (2026-11-07):

| | Result |
|---|---|
| `rp flash deploy` | Dependencies resolved locally, 27.9 MB artifact uploaded, endpoint live in 24 s |
| Worker image | Runpod's `runpod/queue:py3.12-latest`, artifact extracted at boot in 1.1 s |
| First call, dev session / deployed | 74.5 s / 7.9 s `delayTime` |
| After 90 s idle | 1.4–1.7 s, FlashBoot on by default |
| Plain HTTP | `/runsync` with `{"input": {"n": 300}}` — the function's arguments |

<div class="warn" markdown="1">
**Flash copies the deploying API key into each endpoint's template env** (`RUNPOD_API_KEY`), so the worker and every dependency it installs can act on the whole account. The template outlived `undeploy` and `app delete` for up to 90 minutes. Deploy with a key you can revoke. The execution timeout is also off by default: a job with an empty `input` stayed `IN_PROGRESS` until cancelled.
</div>

### Lab 11 — one-click deploy from the Hub

**Hub → Serverless Repos → Faster Whisper → Deploy** builds the repo into Runpod's registry and creates a queue endpoint (max 3 workers, FlashBoot on, 600 s execution timeout, empty template env).

<figure class="shot"><a href="{{ '/assets/img/serverless/hub-deploy-gpu-pools.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/hub-deploy-gpu-pools.webp' | relative_url }}" alt="Deploy Faster Whisper dialog with GPU pools; only the 24 GB PRO pool at $1.34/hr is ticked" loading="lazy" width="1140" height="1400"></a><figcaption>The deploy dialog as it opened: only the 24 GB PRO pool (USD 1.34/hr) ticked. "4 GPUs" counts GPU types in a pool.</figcaption></figure>

| 2026-11-07, 10 s of audio, RTX A4500 | `delayTime` | `executionTime` |
|---|---|---|
| First call / after 90 s idle | 8.9 / 9.5 s | 6.5 / 5.7 s |
| Warm | 0.09 s | 0.9 s |
| Switching to `large-v3` | 0.09 s | 6.4 s, then 1.2 s |

Untick the preselected PRO pool unless you need it. The worker keeps one model loaded and swaps on every change of `model`, so pin one model per endpoint.

[Full lab in the repo →](https://github.com/litkhai/notes-on-runpod/tree/main/serverless)

</div>

<div class="lang" data-lang="ko" markdown="1">

## 한국어

Runpod Serverless 는 코드를 오토스케일 HTTP 엔드포인트로 실행합니다. 요청이 들어오면 워커가 뜨고, 작업을 처리한 뒤 내려갑니다. 과금은 실행된 시간에 대해서만 발생합니다.

### 실습 목록

| 실습 | 상태 | 내용 |
|---|---|---|
| [01-hello-worker](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/01-hello-worker) | 준비됨 | handler → 로컬 테스트 → Docker 이미지 → 배포 |
| [02-llm-chat](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/02-llm-chat) | 준비됨 | GitHub 연동으로 소형 instruct 모델 배포, 가중치는 Runpod 모델 캐시 |
| [03-vllm-endpoint](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/03-vllm-endpoint) | 2026-11-05 실행 | 미리 빌드된 `worker-vllm` 이미지를 스크립트로 배포, OpenAI SDK 클라이언트 |
| [04-load-balancer](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/04-load-balancer) | 2026-11-07 실행, 2026-11-26 REST v2 로 생성 | 로드밸런싱 엔드포인트의 HTTP 서버 워커, 큐 엔드포인트와 지연 비교 |
| [05-bulk-requests](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/05-bulk-requests) | 2026-11-07 실행 | Bulk Requests: 전용 워커의 배치, 청구 내역으로 확인 |
| [06-autoscaling](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/06-autoscaling) | 2026-11-07 실행 | Queue delay 와 Request count 스케일러, 워커당 동시성 |
| [07-streaming](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/07-streaming) | 2026-11-07 실행 | `/stream` 청크 지연, `yield` 한 번의 비용, 제너레이터와 `/runsync` |
| [08-job-lifecycle](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/08-job-lifecycle) | 2026-11-07 실행 | 작업이 끝나는 모든 방식: 실패, 취소, 시간 초과, 만료, purge, 재시도 |
| [09-active-workers](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/09-active-workers) | 2026-11-07 실행 | 활성 워커 하나를 한 시간: 콜드 스타트와 청구 |
| [10-flash](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/10-flash) | 2026-11-07 실행 | Flash (`runpod` 2.x, `rp flash`): Dockerfile 없이 데코레이터 함수를 배포 |
| [11-hub](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/11-hub) | 2026-11-07 실행 | Hub 에서 Faster Whisper 원클릭 배포: 콘솔이 만드는 것, 콜드·웜 호출 |

### 모델은 어디에 두는가

선택지는 넷입니다. 보통은 세 번째가 답이고, 네 번째는 SDK 1.12 에 추가됐습니다.

| 위치 | 콜드 스타트 | 이미지 크기 | 다운로드 과금 |
|---|---|---|---|
| 런타임 다운로드 | 느림, 새 워커마다 | 작음 | **있음** |
| 이미지에 굽기 | 빠름 | 매우 큼 | 없음, 대신 빌드·pull 이 느림 |
| **Runpod 모델 캐시** | 수 초 | 작음 | **없음** |
| **`VolumeCache`** (SDK 1.12+) | 첫 회 이후 수 초 | 작음 | 없음 — 대신 네트워크 볼륨 비용 |

엔드포인트의 **Model** 필드에 Hugging Face ID 를 넣으면 Runpod 이 호스트의 `/runpod-volume/huggingface-cache/hub` 에 가중치를 캐시하고 그 호스트의 워커들이 공유합니다. 코드는 Git 에, 가중치는 Git 밖에 — 둘은 경쟁 관계가 아니라 함께 쓰는 관계입니다.

가중치가 왜 콜드스타트의 핵심 문제인지, 그리고 이 네 가지 선택지 뒤에 있는 일반적인 레버 — 가중치를 이미지에서 분리, `safetensors` 로 mmap, 따뜻한 호스트 캐시, 스냅샷 복원 — 는 [GPU·LLM 기초 → 운영]({{ '/readings/gpu-llm-basics/#operations-ko' | relative_url }}) 에 있습니다.

<figure class="shot"><a href="{{ '/assets/img/serverless/edit-model-field.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/edit-model-field.webp' | relative_url }}" alt="Edit endpoint 화면: 리비전까지 고정한 Hugging Face URL 이 들어간 Model 칸" loading="lazy" width="1400" height="998"></a><figcaption>Edit endpoint → <strong>Model</strong> (02-llm-chat): 콜론 뒤에 리비전을 고정한 Hugging Face 링크. 이 칸에 해당하는 API 는 없다. 그 아래에는 Hugging Face 토큰이 없을 때 경고가 새로 뜬다.</figcaption></figure>

**7B vLLM 엔드포인트로 잰 결과 (C32, 2026-11-07).** Model 칸을 채우자 콜드 스타트 네 번 모두 가중치 다운로드 단계가 아예 없었습니다. 샤드는 호스트 캐시에서 5–46 초 만에 읽혔고, 같은 이미지의 이전 콜드 스타트는 매번 먼저 내려받았습니다(9.6–55.9 초). 다만 콜드 스타트마다 컨테이너는 새로 만들어지고 vLLM 도 다시 시작하므로 `delayTime` 은 0 이 아니라 86–130 초로 줄었습니다 ([FINDINGS](https://github.com/litkhai/notes-on-runpod/blob/main/inference-characterization/FINDINGS.md)).

네트워크 볼륨은 도움이 되지 않았습니다. 가중치를 `/runpod-volume` 에 두자 콜드 스타트가 138–195 초로, 매번 내려받을 때보다 길었습니다 ([Storage → 모델 가중치]({{ '/readings/storage/#model-weights-ko' | relative_url }}), C35).

<div class="warn" markdown="1">
핸들러를 여기에 맞춰 작성해야 합니다. `HF_HUB_OFFLINE` 는 `huggingface_hub` 가 import 될 때 읽히므로, `transformers` 를 import 한 뒤에 설정하면 아무 효과 없이 무시됩니다. 캐시에서 서빙한다고 믿는 동안 실제로는 과금되며 다운로드하게 됩니다.
</div>

### 핵심 개념

**Handler** — `job` 딕셔너리를 받아 JSON 직렬화 가능한 값을 반환하는 함수입니다. 호출자의 payload 는 `job["input"]` 에 들어옵니다. `runpod.serverless.start({"handler": handler})` 를 호출하면 SDK 가 제어권을 가져가 작업 큐를 폴링하며 작업마다 handler 를 실행합니다.

**콜드 스타트** — 워밍된 워커가 없을 때 들어온 요청은 이미지를 받고 컨테이너를 띄우는 시간을 먼저 거칩니다. 모델 로딩을 handler 안이 아니라 모듈 스코프에 둬야 하는 이유입니다. 모듈 스코프는 워커당 1회, handler 는 요청당 1회 실행됩니다.

**FlashBoot** — REST v2 에서는 켜고 끄는 값이 아니라 모드입니다. `OFF` (스펙 기본값), 여유 워커가 있으면 멈춰 둔 워커를 되살리는 `FLASHBOOT`, 콘솔 설명상 유휴 GPU 에 워커를 미리 올려 두는 `PRIORITY_FLASHBOOT`. `PRIORITY_FLASHBOOT` 는 GPU·CPU 엔드포인트 모두 생성과 변경에서 `400 Priority FlashBoot is enabled by Runpod sales` 로 거부되어 (2026-11-24, [#119](https://github.com/litkhai/notes-on-runpod/issues/119)) 측정하지 못했습니다.

**엔드포인트 API**

| 경로 | 동작 |
|---|---|
| `POST /run` | 비동기 — 작업 `id` 반환, `/status/{id}` 로 폴링 |
| `POST /runsync` | 동기 — 완료까지 대기 후 결과 반환. 짧은 작업에 적합 |
| `GET /status/{id}` | 작업 상태 및 결과 |

기본 URL 은 `https://api.runpod.ai/v2/{ENDPOINT_ID}` 이며 `Authorization: Bearer $RUNPOD_API_KEY` 로 인증합니다.

<figure class="shot"><a href="{{ '/assets/img/serverless/endpoint-quick-start.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/endpoint-quick-start.webp' | relative_url }}" alt="엔드포인트 Overview 탭과 /runsync 용 Quick start cURL" loading="lazy" width="1400" height="998"></a><figcaption>엔드포인트 Overview (02-llm-chat): Quick start 는 <code>https://api.runpod.ai/v2/{ENDPOINT_ID}</code> 에 같은 <code>/runsync</code> 호출을 만들어 주고, 아래 패널은 엔드포인트를 빌드한 저장소, 브랜치, 모델을 보여준다.</figcaption></figure>

### 실습 01 — Hello Worker

```bash
cd serverless/01-hello-worker
uv venv --python 3.11 .venv
uv pip install --python .venv/bin/python -r requirements.txt

.venv/bin/python handler.py                 # test_input.json 1회 실행
.venv/bin/python handler.py --rp_serve_api  # :8000 로컬 API
```

로컬 API 서버는 배포된 엔드포인트와 완전히 동일한 형태를 반환합니다.

```json
{"id":"test-1bec00ea-…","status":"COMPLETED",
 "output":{"greeting":"Hello, Kee Hoon!","worker_id":"local"}}
```

<figure class="shot"><a href="{{ '/assets/img/serverless/hello-world-request.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/hello-world-request.webp' | relative_url }}" alt="01-hello-world 의 Requests 탭과 COMPLETED 작업" loading="lazy" width="1400" height="998"></a><figcaption>같은 핸들러를 01-hello-world 로 배포하고 엔드포인트의 Requests 탭에서 호출한 결과, 2026-11-07: 같은 모양이고, CPU 워커가 뜨는 동안 <code>delayTime</code> 3385 ms, <code>executionTime</code> 140 ms.</figcaption></figure>

이후 빌드합니다. platform 플래그에 주의하세요.

```bash
docker build --platform linux/amd64 -t <사용자>/hello-worker:v1.0.0 .
```

<div class="warn" markdown="1">
Apple Silicon 에서는 `--platform linux/amd64` 가 필수입니다. Runpod 워커는 amd64 이며, arm64 이미지는 쓸만한 로그도 없이 기동에 실패합니다.

`:latest` 는 피하세요. Runpod 이 이미지를 캐시하므로, 가변 태그를 쓰면 워커가 이전 빌드를 계속 서빙하면서도 겉으로는 표시가 나지 않을 수 있습니다.
</div>

### GitHub 연동 배포

Runpod 이 저장소를 클론해 직접 이미지를 빌드하고 자체 레지스트리에 보관합니다. Docker Hub 계정도, 에뮬레이션 빌드도 필요 없습니다. 이 저장소는 실습마다 디렉토리가 나뉘므로 **Dockerfile Path** 를 `/serverless/01-hello-worker/Dockerfile` 로 지정하세요.

<div class="warn" markdown="1">
**Build context 를 지정하고, 빌드 트리거 전에 저장하세요.** Runpod 은 컨텍스트 기본값이 저장소 루트이고 기본 화면에서는 Dockerfile 경로만 묻기 때문에, `COPY handler.py .` 가 `"/handler.py": not found` 로 실패합니다. 실패한 빌드 로그에서 컨텍스트가 마지막 위치 인자로 드러납니다.

```
docker buildx build --file /app/<id>/temp/serverless/01-hello-worker/Dockerfile \
                    /app/<id>/temp          <- 컨텍스트
```

**Advanced settings → Build context** 에 `/serverless/01-hello-worker` 를 넣으면 해결되며, 빌드 성공으로 확인했습니다. 함정은 순서입니다. 저장이 반영되기 전에 `git push` 로 시작된 빌드는 이전 설정을 써서 똑같이 실패하고, 필드가 고장난 것처럼 보입니다.

이렇게 하면 각 실습이 자체 완결적으로 유지되며, 이는 Runpod 자체 저장소 방식과 같습니다. `runpod-workers/*` 는 워커마다 저장소를 두고 Dockerfile 을 루트에 놓고, `runpod/containers` 모노레포는 bake 타겟마다 `context = "official-templates/<name>"` 을 지정합니다. 조직 어디에도 루트 기준 `COPY` 경로는 없습니다.
</div>

<figure class="shot"><a href="{{ '/assets/img/serverless/edit-build-context.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/edit-build-context.webp' | relative_url }}" alt="Branch, Dockerfile path, Build context 가 있는 Repository configuration" loading="lazy" width="1400" height="998"></a><figcaption>기존 엔드포인트를 편집할 때 이 칸의 위치: 브랜치, Dockerfile 경로 옆의 <strong>Repository configuration → Build context</strong> (02-llm-chat).</figcaption></figure>

<div class="note" markdown="1">
**재배포 — 문서와 실제가 다릅니다.** 문서는 변경사항이 "won't automatically be pushed to your endpoint" 이며 **GitHub 릴리스**가 필요하다고 합니다. 실제로는 연결된 브랜치에 푸시할 때마다 빌드가 돕니다. 02-llm-chat 은 2026-11-07 까지 `main` 머지마다 하나씩 릴리스 24개가 쌓였고, 워커 파일을 하나도 바꾸지 않은 머지도 포함됩니다 (아래 캡처). 머지할 때마다 재빌드와 새 릴리스가 생긴다고 보세요. 이전 빌드는 Builds 탭에서 롤백할 수 있습니다.

*"Could not find runpod.serverless.start() in your repo"* 는 새 저장소에서 오탐일 수 있습니다. 색인이 늦는 GitHub 코드 검색에 의존하는 검사입니다. 배포를 막는 것은 Dockerfile 검사뿐입니다.
</div>

<figure class="shot"><a href="{{ '/assets/img/serverless/github-releases.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/github-releases.webp' | relative_url }}" alt="02-llm-chat 의 Releases 탭: main 에 머지할 때마다 릴리스 하나" loading="lazy" width="1400" height="998"></a><figcaption>Releases (02-llm-chat), 2026-11-07: 릴리스 #24 는 <code>inference-characterization/</code> 파일만 바꾼 PR #51 의 머지다.</figcaption></figure>

**저장소 이름을 바꾼 뒤** ([#210](https://github.com/litkhai/notes-on-runpod/issues/210)). 연결은 이름이 아니라 저장소를 따라갑니다. 2026-12-14 에 `litkhai/runpod-hols` 가 `litkhai/notes-on-runpod` 로 바뀌었고, 두 엔드포인트 모두 이름 변경 머지와 그다음 머지를 빌드해 배포했습니다. 빌드 이미지 이름은 이름 변경 커밋에서 바로 `litkhai-runpod-hols-main-…` 에서 `litkhai-notes-on-runpod-main-…` 으로 바뀌었습니다 (`GET /v2/serverless/{id}/builds`). 엔드포인트의 **GitHub repository** 필드는 여전히 옛 이름을 보여주고 그 주소로 링크하며, GitHub 가 새 주소로 넘겨줍니다. 다시 연결할 것은 없었습니다. 2026-12-14 에 읽기만 했고 콘솔에서는 아무것도 바꾸지 않았습니다.

<figure class="shot"><a href="{{ '/assets/img/serverless/rename-repo-field.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/rename-repo-field.webp' | relative_url }}" alt="02-llm-chat 엔드포인트 정보: GitHub repository 가 여전히 litkhai/runpod-hols" loading="lazy" width="1568" height="124"></a><figcaption>이름 변경 뒤의 02-llm-chat, 2026-12-14: <strong>GitHub repository</strong> 필드는 옛 이름 그대로입니다.</figcaption></figure>

<figure class="shot"><a href="{{ '/assets/img/serverless/rename-builds.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/rename-builds.webp' | relative_url }}" alt="02-llm-chat 의 Builds 탭: 이름 변경 머지와 그다음 머지가 main 에서 빌드됨" loading="lazy" width="1254" height="411"></a><figcaption>Builds (02-llm-chat), 같은 날: 이름 변경 머지와 다음 머지가 모두 빌드됐고 최신 빌드가 활성입니다.</figcaption></figure>

### 실제 엔드포인트 실측

GitHub 연동으로 배포한 실습 01, CPU 워커, `workers_min = 0` 기준입니다.

| 요청 | `delayTime` | `executionTime` |
|---|---|---|
| 첫 요청 (콜드) | 3,704 ms | 222 ms |
| 워밍 후 | 776~806 ms | 194~217 ms |
| 첫 요청 (콜드), SDK 2.4.0 (2026-11-25) | 2,285 ms | 145 ms |
| 워밍 후, SDK 2.4.0 | 92~95 ms | 137~140 ms |

`delayTime` 은 큐 대기와 워커 기동, `executionTime` 은 핸들러 실행입니다. 핸들러는 오차 수준이고 첫 요청의 대부분이 콜드 스타트입니다. `workers_min = 0` 이 비용으로 얻고 지연시간으로 치르는 것이 정확히 이것입니다.

<figure class="shot"><a href="{{ '/assets/img/serverless/hello-world-metrics.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/hello-world-metrics.webp' | relative_url }}" alt="01-hello-world 의 Metrics 탭: 요청 7건 완료, 실행 시간 차트" loading="lazy" width="1400" height="998"></a><figcaption>2026-11-07 재실행, 요청 7건: 콜드 스타트의 <code>delayTime</code> 은 4,755 ms 와 3,092 ms (워커 두 개가 떴다), 웜 요청은 620–845 ms 로 표와 같은 모양이었다. Metrics 탭이 요청별로 그려 준다.</figcaption></figure>

<div class="warn" markdown="1">
**`{"input": {}}` 는 응답이 오지 않습니다.** 빈 입력 객체는 90초 동안 0바이트 응답에 `retries: 1` 이 붙은 채 멈췄고, 재현됩니다. 핸들러 버그가 아닙니다. `{"input": {"other": 1}}` 은 완전히 같은 기본값 경로를 타면서 즉시 응답합니다. 키를 최소 하나는 보내세요.

**`/runsync` 가 `IN_PROGRESS` 를 반환할 수 있습니다.** 항상 `output` 이 담긴 `COMPLETED` 가 오는 것은 아니므로 `/status/{id}` 폴링을 대비하세요.
</div>

### API 로 보는 엔드포인트 지표

REST v2 는 콘솔 **Metrics** 탭의 시계열과 엔드포인트별 워커·빌드·릴리스를 돌려줍니다. 모두 `serverless:read` 만 있으면 됩니다. 2026-11-24 에 `01-hello-world` 와 `02-llm-chat` 으로 조회했습니다 ([#104](https://github.com/litkhai/notes-on-runpod/issues/104)).

| 호출 | 돌려주는 것 |
|---|---|
| `GET /v2/serverless/{id}/metrics/requests` | 구간별 요청·완료·실패·재시도 수, `delayTimeMs`·`executionTimeMs` 의 min, max, p70–p98, 합계 |
| `…/metrics/cold-starts` | 구간별 횟수와 `durationMs` 백분위 |
| `…/metrics/workers` | 구간별 idle, initializing, running, throttled, unhealthy |
| `GET /v2/serverless/{id}/workers` | 현재 워커의 데이터센터, GPU 종류, 이미지, 엔드포인트 버전과 상태별 개수 |
| `…/builds`, `…/builds/{buildId}` | GitHub 빌드: 커밋, 브랜치, 이미지, 시각 |
| `…/releases` | 엔드포인트 버전마다 필드별 `diff` 와 원인이 된 빌드 |

`interval` 은 `1m`, `5m`, `15m`, `30m`, `1h`, `6h`, `12h`, `1d` 중 하나입니다 (`day` 는 422). 기본 구간은 최근 24시간이고 90일까지 거슬러 올라갑니다.

**수치가 콘솔과 같습니다.** `01-hello-world` 의 2026-11-07 은 API 로 요청 77, 완료 77, 실행 시간 합계 17,044 ms, 콜드 스타트 11회 합계 29,146 ms 였고, 같은 기간 Metrics 탭은 77 / 77, 17.04 s, 11, 29.15 s 입니다.

<figure class="shot"><a href="{{ '/assets/img/serverless/metrics-tab-api-compare.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/metrics-tab-api-compare.webp' | relative_url }}" alt="01-hello-world 의 Metrics 탭, 11월 6일–9일: 요청 77, 완료 77, 실행 시간 17.04 s, 콜드 스타트 11" loading="lazy" width="1400" height="729"></a><figcaption>01-hello-world, Metrics 탭, 2026-11-06–11-09. <code>metrics/requests</code>, <code>metrics/cold-starts</code> 와 합계가 같다.</figcaption></figure>

안 된 것:

- **워커 로그는 키에 GraphQL 권한이 있어야 합니다.** `GET …/workers/{workerId}/logs` (Server-Sent Events) 는 idle 워커, 작업을 실행 중인 워커 (2026-11-24 `01-hello-world` 작업 1건), 작업이 끝난 직후의 같은 워커 모두에 403 *Access to the requested resource was denied* 를 돌려줬습니다. 다른 거부와 달리 범위 메시지가 아닙니다. REST *All resources* 에 GraphQL Read / Write 와 `api.runpod.ai` 까지 준 임시 키로는 200 과 함께 `system` 줄 (컨테이너 생성, 이미지 pull, `worker is ready`) 이 흘러나왔고, REST *All resources* 만 준 키로는 다시 403 이었습니다. 스펙에는 `serverless:read` 만 적혀 있습니다. GraphQL Read only 는 시도하지 않았습니다. `source=container` 는 12초 안에 아무것도 보내지 않았습니다.
- **빌드 로그.** builds 설명은 `…/builds/{buildId}/logs` 를 가리키지만, 그 경로는 스펙에 없고 404 를 돌려줍니다.
- **워커 수가 다릅니다.** `/workers` 는 다섯 (idle 넷, initializing 하나) 을, 콘솔 Workers 탭은 둘을 보여줬습니다.

### 실습 02 — GitHub 로 배포한 LLM 채팅

실습 02 는 `Qwen/Qwen2.5-1.5B-Instruct` 를 GitHub 연동으로 배포하고, 가중치는 엔드포인트의 **Model** 필드로 공급합니다. 아래는 모두 2026-10-11 에 실행한 결과이며, 전체 기록은 [실습 README](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/02-llm-chat#한국어) 에 있습니다.

**캐시는 문서에 적힌 경로에 있습니다.** 문서와 SDK 가 서로 다른 위치를 말하므로 핸들러가 둘 다 확인하고 `cache_probe` 한 줄을 로그에 남깁니다. 채워진 쪽은 문서 경로 `/runpod-volume/huggingface-cache/hub/models--Qwen--Qwen2.5-1.5B-Instruct/snapshots/989aa79…` 였고, `/runpod/cache` 는 존재하지 않았습니다.

| 요청 (RTX A5000, idle timeout 5초, FlashBoot 끔) | `delayTime` | `executionTime` |
|---|---|---|
| 첫 프롬프트 | 12,142 ms | 1,259 ms |
| 같은 프롬프트 재요청 | 126 ms | 846 ms |
| `messages` 형식 | 133 ms | 305 ms |

12초는 컨테이너 기동, import, 모델 로드 2.37초, SDK fitness check 를 합친 시간입니다. 이미지는 이미 호스트에 있었습니다. 빌드 직후에 pull 이 일어나기 때문입니다.

<div class="warn" markdown="1">
**16 GB, 24 GB 풀에서 Blackwell GPU 가 배정될 수 있습니다.** 이 풀에는 `NVIDIA RTX PRO 6000 Blackwell Server Edition MIG 1g.24gb` 조각(sm_120)이 섞여 있습니다. CUDA 12.6 torch 는 sm_90 까지만 지원하므로 워커가 `no kernel image is available for execution on the device` 를 남기고 `Worker is unhealthy, exiting.` 으로 종료했습니다. 같은 이미지가 RTX A5000 에서는 정상 동작했습니다. 해결책은 CUDA 12.8 베이스 `pytorch/pytorch:2.9.1-cuda12.8-cudnn9-runtime` 로 바꾸고, 엔드포인트의 최소 CUDA 버전을 12.8 로 지정해 오래된 드라이버가 선택되지 않게 하는 것입니다. 이 베이스로 MIG 조각에서 캐시로부터 1.49초 만에 모델을 올렸습니다. 2026-11-26 부터 실습은 `pytorch/pytorch:2.15.0-cuda13.2-cudnn9-runtime` 과 엔드포인트 CUDA 13.2 를 씁니다. 그날 이 풀들에서 Serverless 여유가 있는 GPU 는 모두 CUDA 13.2 만 보고했고, 이미지는 RTX A4500 에서 돌았습니다 ([#143](https://github.com/litkhai/notes-on-runpod/issues/143)).
</div>

<figure class="shot"><a href="{{ '/assets/img/serverless/edit-gpu-generations.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/edit-gpu-generations.webp' | relative_url }}" alt="Previous generation 과 Latest generation 탭으로 나뉜 GPU configuration" loading="lazy" width="1400" height="998"></a><figcaption>콘솔은 이제 풀을 <strong>Previous generation</strong> 과 <strong>Latest generation</strong> ("CUDA 12.8+ 이미지 필요") 으로 나눈다. 02-llm-chat 은 여기서 16 GB 와 24 GB 를, Latest 탭에서 24 GB 풀을 골라 두어서 "You selected GPUs from both generations" 경고가 뜬다. 위에서 설명한 바로 그 상황이다.</figcaption></figure>

<div class="note" markdown="1">
**MIG 타입 고정은 GraphQL 로 해야 했습니다.** REST v1 은 `gpuTypeIds` 에 MIG 타입을 넣으면 거부했습니다. GraphQL `saveEndpoint` 뮤테이션은 풀과 제외 목록을 받습니다. `gpuIds: "AMPERE_24,-NVIDIA RTX A5000,-NVIDIA L4,-NVIDIA GeForce RTX 3090"` 로 MIG 조각만 남았습니다. REST v2 도 같은 형태인 `gpu.pools` 와 `gpu.excludedTypes` 를 받습니다 (2026-11-24 스펙 확인, 재실행하지 않음).

**워커 로그는 끝나지 않습니다.** `https://api.runpod.io/v2/serverless/{endpoint}/workers/{worker}/logs` 는 닫히지 않는 스트림으로 응답해서 일반 `curl` 은 멈춥니다. `curl -m 20` 처럼 클라이언트 타임아웃을 주고 그때까지 받은 내용을 읽으세요.
</div>

**`top_p` 는 샘플링할 때만 넘깁니다.** `temperature: 0` 이면 핸들러는 greedy 디코딩을 하고, 이때 `top_p` 는 아무 효과가 없습니다. transformers 5 는 호출자가 지정했지만 greedy 디코딩이 무시하는 샘플링 플래그에 경고를 내므로, 처음 핸들러는 greedy 요청마다 `generation flags are not valid` 를 남겼습니다. 지금 핸들러는 `temperature` > 0 일 때만 `temperature` 와 `top_p` 를 넘깁니다. 다시 빌드한 워커로 `temperature: 0` 요청을 실행했고, `Started.` 와 `Finished.` 사이에 이 경고가 없었습니다.

### 실습 03 — vLLM 엔드포인트

실습 03 은 Runpod 이 미리 빌드한 `runpod/worker-v1-vllm:v2.33.0` 에 `Qwen/Qwen2.5-1.5B-Instruct` 를 스크립트로 배포하고, OpenAI SDK 로 `https://api.runpod.ai/v2/<endpoint>/openai/v1` 를 호출합니다. 2026-11-05 RTX 4090, FlashBoot 켬, v2.30.2 로 실행했고, 2026-11-26 v2.32.0 (vLLM 0.34.0) 으로 다시 실행했습니다. 콜드 스타트를 포함해 129초 뒤 모델 목록이 나왔고, 채팅 1.0초, 스트림 첫 토큰 0.65초였습니다. 2026-11-27 에는 Responses (`/openai/v1/responses`) 와 Anthropic Messages (`/openai/v1/messages`) 경로도 일반·스트리밍 모두 각각 약 1초에 응답했습니다 ([#162](https://github.com/litkhai/notes-on-runpod/issues/162)). 전체 기록은 [실습 README](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/03-vllm-endpoint) 에 있습니다. 2026-12-07 에 v2.32.2 로: RTX 4090 워커 하나에서 콜드 스타트 114, 108, 78초 (마지막은 FlashBoot 끔), 따뜻할 때 약 60 ms ([#174](https://github.com/litkhai/notes-on-runpod/issues/174)). 2026-12-14 에 v2.33.0 (vLLM 0.35.0) 으로: 콜드 스타트 포함 253초 뒤 모델 목록, 채팅 1.1초, Responses 와 Anthropic Messages 경로도 일반·스트리밍 모두 다시 응답했습니다 ([#199](https://github.com/litkhai/notes-on-runpod/issues/199)).

| 워커가 뜬 뒤 | 결과 |
|---|---|
| `models.list()` | `['Qwen/Qwen2.5-1.5B-Instruct']` |
| 채팅, 40+20 토큰 | 1.6초 |
| 스트리밍 | 첫 토큰 0.76초 |

<div class="warn" markdown="1">
**첫 콜드 스타트는 15분이었고, 그중 vLLM 은 77초였습니다.** 워커 로그를 보면 호스트에 캐시돼 있던 이미지 로딩에 3분 52초, 이어서 `worker is ready` 뒤 `create container` 까지 아무 로그 없이 10분 14초가 지났습니다. 첫 요청은 **7분 12초 만에 HTTP 520** 으로 돌아왔고, 작업은 큐에 남아 컨테이너가 뜬 뒤 재시도에 응답됐습니다. 그 공백 동안 `/health` 는 준비된 워커를 보고했고, `workersMax` 1 인데 워커가 셋 있었습니다. 한 번의 실행이므로 원인은 확정하지 않았습니다.
</div>

<div class="note" markdown="1">
**템플릿 삭제는 1시간 반 이상 기다려야 할 수 있습니다.** 엔드포인트를 지운 뒤 `DELETE /templates/{id}` 가 *"Template is still held by deleted endpoint …, which is pending cleanup"* 으로 응답했습니다. 메시지는 *"within about 90 minutes"* 라고 하지만, 2026-11-05 에는 한 템플릿이 86분에도 거부되다 116분에 지워졌고, 다른 하나는 92분에 지워졌습니다. 실습의 `teardown.py` 는 id 를 남기고 다시 실행하라고 안내합니다.
</div>

**REST v2 로 재실행, 2026-11-24** ([#123](https://github.com/litkhai/notes-on-runpod/issues/123)): 콜드 스타트를 포함해 114초 만에 모델 목록이 돌아왔고 (11월에는 479.8초), 채팅 1.6초, 스트림 첫 토큰 0.77초였으며, 템플릿은 엔드포인트와 함께 바로 삭제됐습니다.

### 실습 04 — 로드밸런싱 엔드포인트

로드밸런싱 엔드포인트는 `https://<id>.api.runpod.ai/<경로>` 를 워커 안의 평범한 HTTP 서버로 바로 보냅니다. 핸들러도 큐도 runpod SDK 도 없습니다. 플랫폼은 워커의 `GET /ping` (기동 중 204, 준비되면 200) 을 보고 라우팅할 곳을 정합니다. REST API 로는 만들 수 없어 콘솔에서 만들고 (`POST /endpoints` 에 유형 필드가 없음), 스케일링은 요청 수 방식만 됩니다.

| 2026-11-07 | 로드밸런서 | 큐 (01-hello-world) |
|---|---|---|
| 콜드 요청, 전체 | 38.6초, 34.0초 | 4.7초, 5.1초 |
| 웜 요청 | **0.34–0.75초** | 1.23–1.38초 |

<figure class="shot"><a href="{{ '/assets/img/serverless/lb-endpoint-overview.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/lb-endpoint-overview.webp' | relative_url }}" alt="엔드포인트 URL 과 PORT, PORT_HEALTH 규약이 보이는 로드밸런서 엔드포인트 개요" loading="lazy" width="1400" height="998"></a><figcaption>로드밸런싱 엔드포인트: 엔드포인트마다 호스트 하나, Requests 대신 <strong>Test</strong> 탭, 그리고 워커 규약 — <code>PORT</code> 의 HTTP 서버, <code>PORT_HEALTH</code> 의 <code>/ping</code>.</figcaption></figure>

- **웜 호출은 2–4배 빠릅니다.** 큐도 상태 왕복도 없습니다.
- **콜드 호출은 붙잡혀 있다가 거절됩니다.** 28–33초 뒤 HTTP 502 를 받았고, 5초 뒤 재시도는 성공했습니다. 줄을 서지 않으므로 클라이언트가 재시도해야 합니다.
- **응답은 앱의 것입니다.** `delayTime`, `executionTime`, `workerId` 가 없습니다.

웜 워커가 있고 클라이언트가 재시도하는, 지연에 민감한 HTTP API 에 쓰세요. 긴 작업과 0 에서 확장하는 동안 살아남아야 하는 요청은 큐를 쓰세요.

### 실습 05 — Bulk Requests

큐 엔드포인트에 **Bulk Requests** 탭이 생겼습니다. `/run` 과 같은 모양의 입력 배열을 `POST /v2/<endpoint>/batch` 로 보내 확정하면, 24시간 안에 "on dedicated workers" 로 실행되고 "billed at a discounted rate" 로 청구된다고 합니다. 콘솔 배너는 "up to 30% off" 라고 합니다.

| 2026-11-07, 01-hello-world (CPU) | 결과 |
|---|---|
| 30건짜리 배치 두 번 | 제출 2–4분 뒤 모두 완료 |
| 실행 위치 | 배치마다 전용 워커 하나, 요청을 차례로 처리 |
| 배치만 돈 시간대의 요율 | **초당 USD 0.0000050 — 일반 요청과 같음** |
| 청구 시간 | 30건에 45초 (건당 1.5초) |

이 CPU 엔드포인트에서는 요율 할인이 보이지 않았습니다. 절약은 요청 30건을 워커 하나에 몰아, 건마다 기동·유휴 시간을 내지 않은 데서 나왔습니다.

**GPU 엔드포인트에서는** (02-llm-chat 을 RTX A5000 으로 고정, Qwen2.5-1.5B, 2026-11-07) 프롬프트 30건 배치가 워커 하나에서 약 3분 만에 끝났습니다 (`delayTime` 93–133초, 건당 0.4–1.0초). 그 시간대 청구는 **초당 USD 0.000198 로, 일반·활성 워커 시간대의 0.000209 보다** 5% 낮았습니다. 그 시간대에는 활성 워커 2분과 콜드 작업 하나도 섞여 있어, 이를 일반 요율로 빼면 배치는 약 8% 할인입니다. 할인은 있지만 "최대 30%" 와는 거리가 멉니다.

### 실습 06 — 오토스케일링과 동시성

최대 워커 5개인 CPU 엔드포인트에 2초짜리 작업 50개를 한꺼번에 보내고, 스케일러 유형별로, 그리고 워커의 `concurrency_modifier` 를 4로 올려 비교했습니다:

| 스케일러 | 동시성 | 쓴 워커 | 모두 끝난 시점 |
|---|---|---|---|
| Queue delay, 4초 | 1 | 5, 모두 2초 안에 | 42.6초 |
| Request count, 25 | 1 | 2, 대기열이 25 아래로 내려가자 하나가 내려감 | 135.6초 |
| Request count, 25 | 4 | 2 | 36.0초 |

- **Queue delay** 는 요청이 기다리기 시작하면 곧바로 상한까지 늘립니다. **Request count** 는 대기 요청 N 개마다 워커 하나를 늘릴 때뿐 아니라 줄일 때도 지켜서, 긴 꼬리를 워커 하나가 처리합니다.
- I/O 위주 핸들러라면 **동시성이 더 싼 확장**입니다. 같은 워커 둘이 거의 네 배 빨리 끝냈습니다.
- 한 번에 하나씩 처리하는 워커는 다음 작업을 가져올 때마다 약 1.3초를 잃었고, 모든 워커의 첫 작업은 `/health` 가 *idle* 이라고 보여 줄 때도 약 3초의 기동 시간을 냈습니다. `/health` 자체도 약 20초 늦었습니다. SDK 2.4.0 에서는 작업 사이 간격이 약 0.3초로 줄었습니다 (2초 작업마다 2.33초, 같은 날 1.12.0 대조군은 3.34초, 2026-11-25, [#138](https://github.com/litkhai/notes-on-runpod/issues/138)).

### 실습 07 — 스트리밍

`return_aggregate_stream: True` 인 제너레이터 핸들러를 `/stream/<id>` 로 읽었습니다 (2026-11-07, CPU):

| | 청크 20개 × 0.5초 | 청크 200개 × 20 ms |
|---|---|---|
| 첫 청크, 워커가 떠 있을 때 | 1.6–1.7초 | 0.95초 |
| 첫 청크, 워커가 떠 있을 때, SDK 2.4.0 (2026-11-25) | 0.95–1.06초 | 0.74–0.84초 |
| 청크 생성 → 수신, 중앙값 | 0.31–0.37초 | 0.51–0.55초 |
| 핸들러 시간 | 10초 분량에 11.1초 | **4초 분량에 13.0–13.4초** |
| `/runsync` | 12.2초 뒤 한꺼번에 | 14.9초 뒤 한꺼번에 |

- `/stream` 은 롱 폴링입니다. 호출마다 새 청크가 생기는 즉시 돌아옵니다.
- **`yield` 한 번마다 제너레이터가 멈췄습니다.** 2026-11-07 과 11-25 에는 약 45–55 ms, 2026-12-10 에 CPU 워커 다섯 개에서는 **호스트에 따라 25–110 ms** 였고, SDK 2.4.0 과 2.4.1 이 같았습니다 ([#196](https://github.com/litkhai/notes-on-runpod/issues/196)). 초당 50 토큰을 하나씩 yield 하는 모델은 45 ms 에서도 초당 15 토큰 이하로 느려집니다 — 토큰을 묶어서 yield 하세요.
- `/runsync` 와 최종 `/status` 는 끝난 뒤 전체 목록을 한꺼번에 돌려줍니다. 스트리밍은 `/stream` 뿐입니다.

### 실습 08 — 작업이 끝나는 방식

| 경우 | `/status` 가 보여 준 것 (2026-11-07) |
|---|---|
| 핸들러가 예외 발생 | `FAILED`; `error` 에 전체 트레이스백, 호스트 이름, 워커 id |
| 핸들러가 `{"error": ...}` 반환 | `FAILED`; `error` 는 그 문자열 |
| `policy.executionTimeout` 5초 | 12.4초 뒤 `FAILED`, `"executionTimeout exceeded"` |
| 실행 중 / 대기 중 `/cancel` | `CANCELLED`; 실행 중인 작업은 호출이 약 21초 걸림 |
| `/retry` | 같은 id 가 다시 실행; `/health` 가 `retried` 를 셈 |
| `/purge-queue`, `policy.ttl` 만료 | 최종 상태 없음 — 작업이 **404** 로 답함 |
| 긴 `/runsync` | 약 90초 뒤 `IN_PROGRESS` 와 id 반환 |
| 끝난 `/run` 결과 | 약 30분 읽을 수 있고, 그 뒤 404 |

클라이언트는 `error` 를 읽어 세 종류의 `FAILED` 를 구분하고, 제출에 성공한 뒤의 404 는 잃어버린 작업으로 처리하며, 90초에 가까운 작업은 `/runsync` 대신 `/status` 로 넘어가야 합니다. 호출자에게 트레이스백을 보이고 싶지 않다면 핸들러에서 예외를 잡으세요.

### 실습 09 — 활성 워커

`workersMin` 1 은 요청 사이에도 워커를 켜 둡니다. 실습 06 의 CPU 엔드포인트에 17:00–18:00 KST 동안 활성 워커 하나를 두고 10분마다 1초짜리 작업을 보냈습니다.

| 2026-11-07, CPU 2 vCPU | 결과 |
|---|---|
| `workersMin` 1 2분 뒤 첫 작업 | `delayTime` 4.4초: 워커가 그때야 시작 |
| 다음 다섯 작업 | 워커 하나, `delayTime` 0.09초 |
| `workersMin` 0 이후 작업 | 새 워커, `delayTime` 3.6초 |
| 활성 시간대 청구 | 3,353초, USD 0.01746 |
| 요율, 활성 vs flex 시간대 | **초당 USD 0.0000052 vs 0.0000050–0.0000052** |

이 CPU 엔드포인트에서는 활성 워커 할인이 보이지 않았습니다. flex 였다면 1분도 안 됐을 작업 6건이 한 시간 가까이 청구됐으니, 활성 워커는 모든 요청에 웜 스타트가 필요한 꾸준한 트래픽에만 두세요.

**GPU 엔드포인트에서는** (02-llm-chat 을 RTX A5000 으로 고정, 21:00–22:00 KST) 첫 작업을 포함해 모든 작업이 같은 웜 워커에서 `delayTime` 0.12–0.14초로 돌았습니다. flex 의 콜드 11–29초와 대비됩니다. 활성 시간대는 3,419초, USD 0.713 이 청구됐고 **초당 USD 0.0002085 로 flex 시간대 (0.0002085) 와 같았습니다.** 여기서도 활성 워커 할인은 없었고, 한 시간 비용은 flex 작업 6건 (USD 0.071) 의 10배였습니다.

### 실습 10 — Flash

Flash 는 이제 메인 SDK (`runpod` 2.x, CLI `rp`) 안에 있습니다. 별도 패키지 `runpod-flash` 는 2026-10-29 부터 수정을 받지 않습니다. `@app.queue(cpu="cpu3c-2-4", dependencies=["numpy"])` 를 단 함수가 평범한 큐 엔드포인트가 되었습니다 (2026-11-07):

| | 결과 |
|---|---|
| `rp flash deploy` | 의존성을 로컬에서 풀고 27.9 MB 아티팩트를 올려 24초 만에 가동 |
| 워커 이미지 | Runpod 의 `runpod/queue:py3.12-latest`, 부팅 때 1.1초 만에 아티팩트를 풂 |
| 첫 호출, dev 세션 / 배포 | `delayTime` 74.5초 / 7.9초 |
| 90초 유휴 뒤 | 1.4–1.7초, FlashBoot 가 기본으로 켜짐 |
| 일반 HTTP | `{"input": {"n": 300}}` 로 `/runsync` — 함수의 인자 |

<div class="warn" markdown="1">
**Flash 는 배포한 API 키를 각 엔드포인트의 템플릿 env (`RUNPOD_API_KEY`) 에 복사합니다.** 워커와 그것이 설치하는 모든 의존성이 계정 전체를 다룰 수 있습니다. 템플릿은 `undeploy` 와 `app delete` 뒤에도 최대 90분 남았습니다. 폐기할 수 있는 키로 배포하세요. 실행 시간 제한도 기본으로 꺼져 있어, 빈 `input` 으로 보낸 작업은 취소할 때까지 `IN_PROGRESS` 였습니다.
</div>

### 실습 11 — Hub 원클릭 배포

**Hub → Serverless Repos → Faster Whisper → Deploy** 는 저장소를 Runpod 레지스트리로 빌드하고 큐 엔드포인트를 만듭니다 (최대 워커 3, FlashBoot 켬, 실행 제한 600초, 템플릿 env 비어 있음).

<figure class="shot"><a href="{{ '/assets/img/serverless/hub-deploy-gpu-pools.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/hub-deploy-gpu-pools.webp' | relative_url }}" alt="GPU 풀이 있는 Deploy Faster Whisper 대화상자; USD 1.34/hr 의 24 GB PRO 풀만 선택됨" loading="lazy" width="1140" height="1400"></a><figcaption>처음 열린 배포 대화상자: 24 GB PRO 풀 (USD 1.34/hr) 만 선택돼 있다. "4 GPUs" 는 풀 안의 GPU 종류 수다.</figcaption></figure>

| 2026-11-07, 10초 오디오, RTX A4500 | `delayTime` | `executionTime` |
|---|---|---|
| 첫 호출 / 90초 유휴 뒤 | 8.9 / 9.5초 | 6.5 / 5.7초 |
| 웜 | 0.09초 | 0.9초 |
| `large-v3` 로 바꿀 때 | 0.09초 | 6.4초, 다음엔 1.2초 |

필요하지 않다면 미리 선택된 PRO 풀을 해제하세요. 워커는 모델 하나만 올려 두고 `model` 이 바뀔 때마다 갈아 끼우므로, 엔드포인트마다 모델 하나로 고정하세요.

[저장소에서 전체 실습 보기 →](https://github.com/litkhai/notes-on-runpod/tree/main/serverless)

</div>

<div class="lang" data-lang="zh" markdown="1">

## 简体中文

Runpod Serverless 将你的代码作为自动扩缩的 HTTP 端点运行。请求到达时 worker 启动，处理作业，然后关闭。只按执行时间计费。

### 实验

| 实验 | 状态 | 内容 |
|---|---|---|
| [01-hello-worker](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/01-hello-worker) | 就绪 | handler → 本地测试 → Docker 镜像 → 部署 |
| [02-llm-chat](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/02-llm-chat) | 就绪 | 从 GitHub 部署小型 instruct 模型，权重来自 Runpod 的缓存模型存储 |
| [03-vllm-endpoint](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/03-vllm-endpoint) | 2026-11-05 已运行 | 用脚本部署预构建的 `worker-vllm` 镜像，OpenAI SDK 客户端 |
| [04-load-balancer](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/04-load-balancer) | 2026-11-07 已运行；2026-11-26 通过 REST v2 创建 | 负载均衡端点上的 HTTP 服务器 worker，与队列端点比较延迟 |
| [05-bulk-requests](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/05-bulk-requests) | 2026-11-07 已运行 | Bulk Requests：专用 worker 上的批处理，用账单核对 |
| [06-autoscaling](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/06-autoscaling) | 2026-11-07 已运行 | Queue delay 与 Request count 扩缩器、每个 worker 的并发 |
| [07-streaming](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/07-streaming) | 2026-11-07 已运行 | `/stream` 分块延迟、每次 `yield` 的开销、生成器下的 `/runsync` |
| [08-job-lifecycle](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/08-job-lifecycle) | 2026-11-07 已运行 | 任务结束的所有方式：失败、取消、超时、过期、清空、重试 |
| [09-active-workers](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/09-active-workers) | 2026-11-07 已运行 | 一个 active worker 运行一小时：冷启动与账单 |
| [10-flash](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/10-flash) | 2026-11-07 已运行 | Flash（`runpod` 2.x，`rp flash`）：不写 Dockerfile 部署一个装饰过的函数 |
| [11-hub](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/11-hub) | 2026-11-07 已运行 | 从 Hub 一键部署 Faster Whisper：控制台创建了什么，冷/热调用 |

### 模型放在哪里

有四种选择。通常答案是第三种；第四种是 SDK 1.12 新增的。

| 位置 | 冷启动 | 镜像大小 | 下载是否计费？ |
|---|---|---|---|
| 运行时下载 | 慢，每个新 worker 都要下载 | 小 | **是** |
| 打包进镜像 | 快 | 巨大 | 否，但构建和拉取都很慢 |
| **Runpod 缓存模型** | 几秒 | 小 | **否** |
| **`VolumeCache`**（SDK 1.12+） | 首次之后几秒 | 小 | 否——但要为 network volume 付费 |

在端点的 **Model** 字段填入 Hugging Face ID，Runpod 就会把权重缓存到主机上的 `/runpod-volume/huggingface-cache/hub`，由该主机上的 worker 共享。代码放在 Git 里，权重放在 Git 之外——两者是组合关系，而不是竞争关系。

为什么权重是冷启动的症结，以及这四种选项背后的通用手段——把权重放在镜像之外、用 `safetensors` 做 mmap、预热的主机缓存、快照恢复——见 [GPU 与 LLM 基础 → 运维]({{ '/readings/gpu-llm-basics/#operations-zh' | relative_url }})。

<figure class="shot"><a href="{{ '/assets/img/serverless/edit-model-field.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/edit-model-field.webp' | relative_url }}" alt="Edit endpoint 表单：Model 字段中填有固定到某个 revision 的 Hugging Face URL" loading="lazy" width="1400" height="998"></a><figcaption>Edit endpoint → <strong>Model</strong>（02-llm-chat）：一个 Hugging Face 链接，冒号后固定了 revision。这个字段没有对应的 API。下方现在会在未设置 Hugging Face token 时给出警告。</figcaption></figure>

**用 7B vLLM 端点实测（C32，2026-11-07）。** 填写 Model 字段后，四次冷启动都完全没有权重下载步骤——分片从主机缓存加载，用时 5–46 秒；而同一镜像此前的每次冷启动都要先下载权重（9.6–55.9 秒）。每次冷启动仍会创建新容器并重启 vLLM，因此 `delayTime` 降到 86–130 秒，而不是降到零（[FINDINGS](https://github.com/litkhai/notes-on-runpod/blob/main/inference-characterization/FINDINGS.md)）。

network volume 没有帮助：把权重放在 `/runpod-volume` 上，冷启动需要 138–195 秒，比每次都下载还慢（[Storage → 模型权重]({{ '/readings/storage/#model-weights-zh' | relative_url }})，C35）。

<div class="warn" markdown="1">
handler 必须为此专门编写。`HF_HUB_OFFLINE` 在 `huggingface_hub` 被导入时读取，所以在导入 `transformers` 之后再设置它会静默失效——你以为在从缓存提供服务，实际上却在计费期间下载。
</div>

### 核心概念

**Handler**——一个接收 `job` 字典并返回任意可 JSON 序列化值的函数。`job["input"]` 中是调用方的 payload。`runpod.serverless.start({"handler": handler})` 把控制权交给 SDK，由它轮询作业队列，并为每个作业调用你的 handler。

**冷启动**——在没有热 worker 时到达的请求，必须先拉取镜像并启动容器。这就是模型加载应放在模块作用域、而不是 handler 内部的原因：模块作用域每个 worker 运行一次，handler 每个请求运行一次。

**FlashBoot**——在 REST v2 中是一种模式而不是开关：`OFF`（规范默认值）、在有空闲时恢复已暂停 worker 的 `FLASHBOOT`，以及控制台描述为预先把 worker 加载到空闲 GPU 上的 `PRIORITY_FLASHBOOT`。无论 GPU 还是 CPU endpoint，`PRIORITY_FLASHBOOT` 在创建和更新时都被拒绝——`400 Priority FlashBoot is enabled by Runpod sales`（2026-11-24，[#119](https://github.com/litkhai/notes-on-runpod/issues/119)）——因此没有测量。

**端点 API**

| 路由 | 行为 |
|---|---|
| `POST /run` | 异步——返回作业 `id`，轮询 `/status/{id}` |
| `POST /runsync` | 同步——阻塞并返回输出。最适合短作业 |
| `GET /status/{id}` | 作业状态和结果 |

基础 URL 是 `https://api.runpod.ai/v2/{ENDPOINT_ID}`，使用 `Authorization: Bearer $RUNPOD_API_KEY` 认证。

<figure class="shot"><a href="{{ '/assets/img/serverless/endpoint-quick-start.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/endpoint-quick-start.webp' | relative_url }}" alt="端点 Overview 标签页和 /runsync 的 Quick start cURL" loading="lazy" width="1400" height="998"></a><figcaption>端点 Overview（02-llm-chat）：Quick start 在 <code>https://api.runpod.ai/v2/{ENDPOINT_ID}</code> 上生成同样的 <code>/runsync</code> 调用，下方面板显示构建该端点的仓库、分支和模型。</figcaption></figure>

### 实验 01 — Hello Worker

```bash
cd serverless/01-hello-worker
uv venv --python 3.11 .venv
uv pip install --python .venv/bin/python -r requirements.txt

.venv/bin/python handler.py                 # runs test_input.json once
.venv/bin/python handler.py --rp_serve_api  # local API on :8000
```

本地 API 服务器返回的形态与已部署端点完全相同：

```json
{"id":"test-1bec00ea-…","status":"COMPLETED",
 "output":{"greeting":"Hello, Kee Hoon!","worker_id":"local"}}
```

<figure class="shot"><a href="{{ '/assets/img/serverless/hello-world-request.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/hello-world-request.webp' | relative_url }}" alt="01-hello-world 的 Requests 标签页和一个 COMPLETED 作业" loading="lazy" width="1400" height="998"></a><figcaption>同一个 handler 部署为 01-hello-world，并在端点的 Requests 标签页调用，2026-11-07：结构相同，CPU worker 启动期间 <code>delayTime</code> 为 3385 ms，<code>executionTime</code> 为 140 ms。</figcaption></figure>

然后构建——注意 platform 标志：

```bash
docker build --platform linux/amd64 -t <user>/hello-worker:v1.0.0 .
```

<div class="warn" markdown="1">
在 Apple Silicon 上 `--platform linux/amd64` 是必需的。Runpod worker 是 amd64，arm64 镜像会启动失败，而且没有任何有用的日志输出。

避免使用 `:latest`。Runpod 会缓存镜像，可变标签可能让 worker 继续提供上一次构建的版本，而没有任何明显迹象。
</div>

### 从 GitHub 部署

Runpod 可以克隆仓库、自行构建镜像并托管在自己的镜像仓库中——不需要 Docker Hub 账号，也不需要模拟构建。对本仓库，由于每个实验都在各自的目录中，请将 **Dockerfile Path** 设为 `/serverless/01-hello-worker/Dockerfile`。

<div class="warn" markdown="1">
**设置 Build context，并在触发构建之前保存。** Runpod 默认把上下文设为仓库根目录，而主表单只询问 Dockerfile 路径，所以 `COPY handler.py .` 会以 `"/handler.py": not found` 失败。失败的构建日志中，上下文显示为最后一个位置参数：

```
docker buildx build --file /app/<id>/temp/serverless/01-hello-worker/Dockerfile \
                    /app/<id>/temp          <- context
```

**Advanced settings → Build context** = `/serverless/01-hello-worker` 即可解决——已通过一次成功的构建验证。陷阱在于顺序：在保存尚未生效时由 `git push` 触发的构建会使用旧配置，并以完全相同的方式失败，让人以为这个字段坏了。

这样每个实验都保持自包含，与 Runpod 自己的仓库一致——`runpod-workers/*` 每个 worker 一个仓库，Dockerfile 位于根目录；`runpod/containers` monorepo 则为每个 bake target 设置 `context = "official-templates/<name>"`。该组织中没有任何地方使用相对于根目录的 `COPY` 路径。
</div>

<figure class="shot"><a href="{{ '/assets/img/serverless/edit-build-context.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/edit-build-context.webp' | relative_url }}" alt="包含 Branch、Dockerfile path 和 Build context 的 Repository configuration" loading="lazy" width="1400" height="998"></a><figcaption>编辑已有端点时该字段的位置：<strong>Repository configuration → Build context</strong>，与分支和 Dockerfile 路径并列（02-llm-chat）。</figcaption></figure>

<div class="note" markdown="1">
**重新部署：文档与观察不一致。** 文档说变更 "won't automatically be pushed to your endpoint"，并且需要 **GitHub release**。实际上，每次 push 到所连接的分支都会触发构建：到 2026-11-07，02-llm-chat 已有 24 个 release，每次合并到 `main` 一个，其中包括没有改动 worker 任何文件的合并（见下图）。请预期每次合并都会重新构建并在端点上产生新的 release。之前的构建可以在 Builds 标签页中回滚。

*"Could not find runpod.serverless.start() in your repo"* 在新仓库上可能是误报——该检查依赖 GitHub 的代码搜索索引，而索引有延迟。只有 Dockerfile 检查会阻止部署。
</div>

<figure class="shot"><a href="{{ '/assets/img/serverless/github-releases.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/github-releases.webp' | relative_url }}" alt="02-llm-chat 的 Releases 标签页：每次合并到 main 都有一个 release" loading="lazy" width="1400" height="998"></a><figcaption>Releases（02-llm-chat），2026-11-07：release #24 是 PR #51 的合并，而它只改了 <code>inference-characterization/</code> 下的文件。</figcaption></figure>

**仓库改名之后**（[#210](https://github.com/litkhai/notes-on-runpod/issues/210)）。连接跟随的是仓库本身，而不是名称。2026-12-14 `litkhai/runpod-hols` 改名为 `litkhai/notes-on-runpod`；两个端点都构建并发布了改名合并及其后的一次合并。构建镜像名称在改名提交本身就从 `litkhai-runpod-hols-main-…` 变为 `litkhai-notes-on-runpod-main-…`（`GET /v2/serverless/{id}/builds`）。端点的 **GitHub repository** 字段仍显示并链接旧名称，由 GitHub 重定向。无需重新连接。2026-12-14 只读查看，未在控制台中做任何更改。

<figure class="shot"><a href="{{ '/assets/img/serverless/rename-repo-field.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/rename-repo-field.webp' | relative_url }}" alt="02-llm-chat 端点详情：GitHub repository 仍为 litkhai/runpod-hols" loading="lazy" width="1568" height="124"></a><figcaption>改名后的 02-llm-chat，2026-12-14：<strong>GitHub repository</strong> 字段保留旧名称。</figcaption></figure>

<figure class="shot"><a href="{{ '/assets/img/serverless/rename-builds.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/rename-builds.webp' | relative_url }}" alt="02-llm-chat 的 Builds 标签页：改名合并及下一次合并均从 main 构建" loading="lazy" width="1254" height="411"></a><figcaption>Builds（02-llm-chat），同一天：改名合并和下一次合并都已构建，最新一次为活动构建。</figcaption></figure>

### 在线端点实测

实验 01 从 GitHub 部署，CPU worker，`workers_min = 0`：

| 请求 | `delayTime` | `executionTime` |
|---|---|---|
| 第一次（冷） | 3,704 ms | 222 ms |
| 热 | 776–806 ms | 194–217 ms |
| 第一次（冷），SDK 2.4.0（2026-11-25） | 2,285 ms | 145 ms |
| 热，SDK 2.4.0 | 92–95 ms | 137–140 ms |

`delayTime` 是排队加 worker 启动，`executionTime` 是 handler。handler 的耗时可以忽略不计——第一次请求几乎全是冷启动，这正是 `workers_min = 0` 在成本上换来的、并在延迟上付出的代价。

<figure class="shot"><a href="{{ '/assets/img/serverless/hello-world-metrics.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/hello-world-metrics.webp' | relative_url }}" alt="01-hello-world 的 Metrics 标签页：7 个请求完成，执行时间图表" loading="lazy" width="1400" height="998"></a><figcaption>2026-11-07 重新运行，7 个请求：冷启动的 <code>delayTime</code> 为 4,755 ms 和 3,092 ms（起了两个 worker），热请求为 620–845 ms——与上表形态一致。Metrics 标签页按请求绘制。</figcaption></figure>

<div class="warn" markdown="1">
**`{"input": {}}` 永远不会返回。** 空的 input 对象挂起了 90 秒，响应为零字节并带有 `retries: 1`，可稳定复现。这不是 handler 的 bug——`{"input": {"other": 1}}` 走完全相同的默认路径，却立即返回。请始终至少发送一个键。

**`/runsync` 可能返回 `IN_PROGRESS`。** 它并不保证返回带有 `output` 的 `COMPLETED`；请准备好轮询 `/status/{id}`。
</div>

### 通过 API 查看 endpoint 指标

REST v2 返回控制台 **Metrics** 标签页背后的时间序列，以及每个 endpoint 的 worker、构建和发布。所有调用只需要 `serverless:read`。2026-11-24 对 `01-hello-world` 和 `02-llm-chat` 读取（[#104](https://github.com/litkhai/notes-on-runpod/issues/104)）。

| 调用 | 返回内容 |
|---|---|
| `GET /v2/serverless/{id}/metrics/requests` | 每个时间桶的请求、完成、失败、重试数，以及 `delayTimeMs` / `executionTimeMs` 的 min、max、p70–p98 和总计 |
| `…/metrics/cold-starts` | 每个时间桶的次数和 `durationMs` 百分位 |
| `…/metrics/workers` | 每个时间桶的 idle、initializing、running、throttled、unhealthy |
| `GET /v2/serverless/{id}/workers` | 当前 worker 的数据中心、GPU 类型、镜像和 endpoint 版本，以及按状态的计数 |
| `…/builds`、`…/builds/{buildId}` | GitHub 构建：提交、分支、镜像、时间戳 |
| `…/releases` | 每个 endpoint 版本的逐字段 `diff` 以及对应的构建 |

`interval` 取 `1m`、`5m`、`15m`、`30m`、`1h`、`6h`、`12h`、`1d` 之一（`day` 返回 422）。默认窗口为最近 24 小时，最多回溯 90 天。

**数值与控制台一致。** `01-hello-world` 在 2026-11-07：API 给出 77 个请求、77 个完成、执行总时长 17,044 ms、11 次冷启动共 29,146 ms；同一时段的 Metrics 标签页显示 77 / 77、17.04 s、11 和 29.15 s。

<figure class="shot"><a href="{{ '/assets/img/serverless/metrics-tab-api-compare.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/metrics-tab-api-compare.webp' | relative_url }}" alt="01-hello-world 的 Metrics 标签页，11 月 6 日至 9 日：77 个请求、77 个完成、执行时间 17.04 s、冷启动 11 次" loading="lazy" width="1400" height="729"></a><figcaption>01-hello-world，Metrics 标签页，2026-11-06 至 11-09。合计与 <code>metrics/requests</code> 和 <code>metrics/cold-starts</code> 相同。</figcaption></figure>

未成功的部分：

- **Worker 日志要求密钥具有 GraphQL 权限。** `GET …/workers/{workerId}/logs`（Server-Sent Events）对 idle worker、正在运行任务的 worker（2026-11-24 的一个 `01-hello-world` 任务）以及任务完成后的同一 worker 都返回 403 *Access to the requested resource was denied*——不是其他拒绝所带的范围信息。改用一个临时密钥（REST *All resources* 加上 GraphQL Read / Write 和 `api.runpod.ai`）后返回 200，并流出 `system` 行（创建容器、拉取镜像、`worker is ready`）；只给 REST *All resources* 时又是 403。规范中只列出 `serverless:read`。没有尝试 GraphQL Read only。`source=container` 在 12 秒内没有发送任何内容。
- **构建日志。** builds 的说明指向 `…/builds/{buildId}/logs`，但该路径不在规范中，返回 404。
- **Worker 数量不一致。** `/workers` 列出五个（四个 idle、一个 initializing），控制台的 Workers 标签页只显示两个。

### 实验 02 — 从 GitHub 部署的 LLM 聊天

实验 02 从 GitHub 部署 `Qwen/Qwen2.5-1.5B-Instruct`，权重通过端点的 **Model** 字段提供。以下全部在 2026-10-11 运行；完整记录见[实验 README](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/02-llm-chat#what-was-run)。

**缓存位于文档所写的路径。** 文档和 SDK 给出的位置不同，所以 handler 会探测两者并记录一行 `cache_probe`。被填充的是文档路径：`/runpod-volume/huggingface-cache/hub/models--Qwen--Qwen2.5-1.5B-Instruct/snapshots/989aa79…`。`/runpod/cache` 不存在。

| 请求（RTX A5000，idle timeout 5 s，FlashBoot 关闭） | `delayTime` | `executionTime` |
|---|---|---|
| 第一个 prompt | 12,142 ms | 1,259 ms |
| 再次发送相同 prompt | 126 ms | 846 ms |
| `messages` 形式 | 133 ms | 305 ms |

这 12 s 包括容器启动、导入、2.37 s 的模型加载以及 SDK 的 fitness check。镜像已经在主机上——拉取发生在构建之后不久。

<div class="warn" markdown="1">
**16 GB 或 24 GB 的池可能分配给你一块 Blackwell GPU。** 这些池中包括 `NVIDIA RTX PRO 6000 Blackwell Server Edition MIG 1g.24gb` 切片（sm_120）。CUDA 12.6 的 torch 只支持到 sm_90，因此 worker 记录了 `no kernel image is available for execution on the device`，随后 `Worker is unhealthy, exiting.`。同一镜像在 RTX A5000 上运行正常。解决方法是换成 CUDA 12.8 基础镜像 `pytorch/pytorch:2.9.1-cuda12.8-cudnn9-runtime`，并在端点上把最低 CUDA 版本设为 12.8，以免选中较旧的驱动。使用该基础镜像后，模型在 MIG 切片上从缓存加载仅用 1.49 s。自 2026-11-26 起，实验使用 `pytorch/pytorch:2.15.0-cuda13.2-cudnn9-runtime`，端点 CUDA 设为 13.2：当天这些池中有 Serverless 容量的 GPU 都只报告 CUDA 13.2，镜像在 RTX A4500 上运行（[#143](https://github.com/litkhai/notes-on-runpod/issues/143)）。
</div>

<figure class="shot"><a href="{{ '/assets/img/serverless/edit-gpu-generations.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/edit-gpu-generations.webp' | relative_url }}" alt="GPU configuration 分为 Previous generation 和 Latest generation 两个标签页" loading="lazy" width="1400" height="998"></a><figcaption>控制台现在把 GPU 池分成 <strong>Previous generation</strong> 和 <strong>Latest generation</strong>（"需要 CUDA 12.8+ 镜像"）。02-llm-chat 在这里勾选了 16 GB 和 24 GB，在 Latest 标签页又勾选了一个 24 GB 池，因此表单提示 "You selected GPUs from both generations"——正是上面描述的情况。</figcaption></figure>

<div class="note" markdown="1">
**固定 MIG 类型曾需要 GraphQL。** REST v1 不接受 `gpuTypeIds` 中的 MIG 类型。GraphQL 的 `saveEndpoint` mutation 则接受一个池加排除项——`gpuIds: "AMPERE_24,-NVIDIA RTX A5000,-NVIDIA L4,-NVIDIA GeForce RTX 3090"` 之后只剩下 MIG 切片。REST v2 采用同样的形式：`gpu.pools` 加 `gpu.excludedTypes`（2026-11-24 读取规范，未重新运行）。

**worker 日志不会结束。** `https://api.runpod.io/v2/serverless/{endpoint}/workers/{worker}/logs` 以一个永不关闭的流响应，所以普通的 `curl` 会挂起。给它设置客户端超时，例如 `curl -m 20`，然后读取已收到的内容。
</div>

**只在采样时传入 `top_p`。** 当 `temperature: 0` 时，handler 执行贪心解码，此时 `top_p` 不起作用。transformers 5 会对调用方设置、但被贪心解码忽略的采样标志发出警告，所以最初的 handler 在每个贪心请求上都记录了 `generation flags are not valid`。现在 handler 只在 `temperature` > 0 时才构造 `temperature` 和 `top_p`。重新构建的 worker 运行了一个 `temperature: 0` 请求，在 `Started.` 和 `Finished.` 之间没有出现该警告。

### 实验 03 — vLLM 端点

实验 03 用脚本部署 Runpod 预构建的 `runpod/worker-v1-vllm:v2.33.0` 和 `Qwen/Qwen2.5-1.5B-Instruct`，并用 OpenAI SDK 通过 `https://api.runpod.ai/v2/<endpoint>/openai/v1` 调用。于 2026-11-05 在 RTX 4090 上用 v2.30.2 运行，FlashBoot 开启；2026-11-26 用 v2.32.0（vLLM 0.34.0）再次运行：含冷启动 129 秒后列出模型，聊天 1.0 秒，流式首个 token 0.65 秒；2026-11-27 Responses（`/openai/v1/responses`）和 Anthropic Messages（`/openai/v1/messages`）路由在普通和流式两种方式下都在约 1 秒内响应（[#162](https://github.com/litkhai/notes-on-runpod/issues/162)）；完整记录见[实验 README](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/03-vllm-endpoint)。2026-12-07 使用 v2.32.2：同一个 RTX 4090 worker 上三次冷启动分别为 114、108 和 78 秒（最后一次关闭 FlashBoot），热状态约 60 ms（[#174](https://github.com/litkhai/notes-on-runpod/issues/174)）。2026-12-14 使用 v2.33.0（vLLM 0.35.0）：含冷启动 253 秒后列出模型，聊天 1.1 秒，Responses 和 Anthropic Messages 路由在普通和流式下再次响应（[#199](https://github.com/litkhai/notes-on-runpod/issues/199)）。

| worker 启动之后 | 结果 |
|---|---|
| `models.list()` | `['Qwen/Qwen2.5-1.5B-Instruct']` |
| 聊天补全，40+20 tokens | 1.6 s |
| 流式补全 | 首个 token 0.76 s |

<div class="warn" markdown="1">
**第一次冷启动用了 15 分钟，其中 vLLM 占 77 秒。** worker 日志显示，加载一个主机已缓存的镜像用了 3 min 52 s，然后在 `worker is ready` 之后、`create container` 之前有 10 min 14 s 没有任何日志。第一个请求**在 7 min 12 s 后返回 HTTP 520**；作业仍在队列中，容器启动后一次重试得到了响应。在这段空白期间，`/health` 报告有就绪的 worker，并且在 `workersMax` 为 1 的情况下存在三个 worker。仅运行一次——原因尚未确定。
</div>

<div class="note" markdown="1">
**删除模板可能要等一个半小时甚至更久。** 删除端点后，`DELETE /templates/{id}` 返回 *"Template is still held by deleted endpoint …, which is pending cleanup"*。消息称 *"within about 90 minutes"*；2026-11-05 当天，一个模板在 86 分钟时仍被拒绝，到 116 分钟才删除，另一个在 92 分钟删除。实验的 `teardown.py` 会保留 id 并提示你重新运行。
</div>

**在 REST v2 上重跑，2026-11-24**（[#123](https://github.com/litkhai/notes-on-runpod/issues/123)）：包括冷启动在内 114 秒返回模型列表（11 月为 479.8 秒），聊天 1.6 秒，流式首个 token 0.77 秒，模板随 endpoint 一起立即删除。

### 实验 04 — 负载均衡端点

负载均衡端点把 `https://<id>.api.runpod.ai/<路径>` 直接转发给 worker 里的普通 HTTP 服务器——没有 handler、没有队列、也不需要 runpod SDK。平台轮询 worker 的 `GET /ping`（启动中 204，就绪 200）来决定路由。它只能在控制台创建，REST API 不行（`POST /endpoints` 没有类型字段），且只支持按请求数扩缩。

| 2026-11-07 | 负载均衡 | 队列（01-hello-world） |
|---|---|---|
| 冷请求，总计 | 38.6 秒，34.0 秒 | 4.7 秒，5.1 秒 |
| 热请求 | **0.34–0.75 秒** | 1.23–1.38 秒 |

<figure class="shot"><a href="{{ '/assets/img/serverless/lb-endpoint-overview.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/lb-endpoint-overview.webp' | relative_url }}" alt="负载均衡端点概览，显示端点 URL 以及 PORT 和 PORT_HEALTH 约定" loading="lazy" width="1400" height="998"></a><figcaption>负载均衡端点：每个端点一个主机名，用 <strong>Test</strong> 标签页代替 Requests，并写明 worker 约定——<code>PORT</code> 上的 HTTP 服务器，<code>PORT_HEALTH</code> 上的 <code>/ping</code>。</figcaption></figure>

- **热调用快 2–4 倍**——没有队列，也没有状态往返。
- **冷调用会被挂起然后被拒绝：** 28–33 秒后收到 HTTP 502，5 秒后重试成功。请求不会排队，客户端必须重试。
- **响应完全来自应用**——没有 `delayTime`、`executionTime` 或 `workerId`。

适合有热 worker、客户端会重试、对延迟敏感的 HTTP API；长任务以及必须在从零扩容期间保住的请求，仍用队列。

### 实验 05 — Bulk Requests

队列端点现在多了 **Bulk Requests** 标签页：把一组与 `/run` 同形的输入提交到 `POST /v2/<endpoint>/batch` 并 finalize，它会在 24 小时内 "on dedicated workers" 运行，并 "billed at a discounted rate"——控制台横幅写的是 "up to 30% off"。

| 2026-11-07，01-hello-world（CPU） | 结果 |
|---|---|
| 两批，各 30 个请求 | 提交后 2–4 分钟全部完成 |
| 运行位置 | 每批一个专用 worker，请求依次处理 |
| 只跑批处理的那一小时的费率 | **每秒 USD 0.0000050——与普通请求相同** |
| 计费时间 | 30 个请求共 45 秒（每个 1.5 秒） |

在这个 CPU 端点上没有看到费率折扣；省下的钱来自把 30 个请求集中到一个 worker 上，而不是每个请求都付启动和空闲时间。

**在 GPU 端点上**（02-llm-chat 固定为 RTX A5000，Qwen2.5-1.5B，2026-11-07），30 个提示作为一个批次在一个 worker 上约三分钟跑完（`delayTime` 93–133 秒，每个 0.4–1.0 秒）。该小时的计费为**每秒 USD 0.000198，而普通与 active worker 时段为 0.000209**，低 5%；该小时还包含两分钟 active worker 和一个冷启动任务，按普通费率扣除后，批次约便宜 8%。有折扣，但远不到"最高 30%"。

### 实验 06 — 自动扩缩与并发

向最多 5 个 worker 的 CPU 端点一次性发送 50 个 2 秒的任务，分别使用两种扩缩器，并把 worker 的 `concurrency_modifier` 提高到 4：

| 扩缩器 | 并发 | 使用的 worker | 全部完成 |
|---|---|---|---|
| Queue delay，4 秒 | 1 | 5 个，2 秒内全部开始 | 42.6 秒 |
| Request count，25 | 1 | 2 个，队列降到 25 以下后撤掉一个 | 135.6 秒 |
| Request count，25 | 4 | 2 个 | 36.0 秒 |

- **Queue delay** 一旦有请求等待就直接扩到上限；**Request count** 在扩和缩两个方向上都按每 N 个排队请求一个 worker，因此长尾由一个 worker 处理。
- 对 I/O 密集的 handler，**并发是更便宜的扩展方式**：同样两个 worker 快了将近四倍。
- 每次只处理一个任务的 worker 每取一个新任务约损失 1.3 秒；即使 `/health` 显示为 *idle*，每个 worker 的第一个任务仍要付出约 3 秒的启动时间。`/health` 本身约滞后 20 秒。在 SDK 2.4.0 上，任务之间的间隔降到约 0.3 秒（每个 2 秒任务 2.33 秒，同日 1.12.0 对照组为 3.34 秒，2026-11-25，[#138](https://github.com/litkhai/notes-on-runpod/issues/138)）。

### 实验 07 — 流式输出

使用 `return_aggregate_stream: True` 的生成器 handler，通过 `/stream/<id>` 读取（2026-11-07，CPU）：

| | 20 块 × 0.5 秒 | 200 块 × 20 ms |
|---|---|---|
| 第一块，worker 已在运行 | 1.6–1.7 秒 | 0.95 秒 |
| 第一块，worker 已在运行，SDK 2.4.0（2026-11-25） | 0.95–1.06 秒 | 0.74–0.84 秒 |
| 生成 → 收到，中位数 | 0.31–0.37 秒 | 0.51–0.55 秒 |
| handler 用时 | 10 秒的内容用了 11.1 秒 | **4 秒的内容用了 13.0–13.4 秒** |
| `/runsync` | 12.2 秒后一次性返回 | 14.9 秒后一次性返回 |

- `/stream` 是长轮询：每次调用在有新块时立即返回。
- **每次 `yield` 都会让生成器停顿。** 2026-11-07 和 11-25 约 45–55 ms；2026-12-10 在五个 CPU worker 上**随主机不同为 25–110 ms**，SDK 2.4.0 与 2.4.1 相同（[#196](https://github.com/litkhai/notes-on-runpod/issues/196)）。每秒 50 个 token、逐个 yield 的模型即使在 45 ms 时也会被拖慢到每秒 15 个以下——请成组 yield。
- `/runsync` 和最终的 `/status` 只在结束后一次性返回全部列表；只有 `/stream` 是流式的。

### 实验 08 — 任务如何结束

| 情形 | `/status` 显示（2026-11-07） |
|---|---|
| handler 抛出异常 | `FAILED`；`error` 包含完整 traceback、主机名和 worker id |
| handler 返回 `{"error": ...}` | `FAILED`；`error` 即该字符串 |
| `policy.executionTimeout` 5 秒 | 12.4 秒后 `FAILED`，`"executionTimeout exceeded"` |
| 运行中 / 排队中 `/cancel` | `CANCELLED`；运行中的任务调用耗时约 21 秒 |
| `/retry` | 同一个 id 再次运行；`/health` 计入 `retried` |
| `/purge-queue`、`policy.ttl` 过期 | 没有最终状态——任务返回 **404** |
| 长 `/runsync` | 约 90 秒后返回 `IN_PROGRESS` 和 id |
| 已完成的 `/run` 结果 | 约 30 分钟内可读，之后 404 |

客户端应读取 `error` 来区分三种 `FAILED`，把提交成功后的 404 当作丢失的任务，接近 90 秒的任务应从 `/runsync` 退回到 `/status`。若不想让调用方看到 traceback，请在 handler 中捕获异常。

### 实验 09 — active worker

`workersMin` 1 让 worker 在请求之间也保持运行。在实验 06 的 CPU 端点上，17:00–18:00 KST 保持一个 active worker，每十分钟发送一个 1 秒的任务：

| 2026-11-07，CPU 2 vCPU | 结果 |
|---|---|
| 设为 `workersMin` 1 两分钟后的首个任务 | `delayTime` 4.4 秒：worker 这时才启动 |
| 之后五个任务 | 同一个 worker，`delayTime` 0.09 秒 |
| 设回 `workersMin` 0 后的任务 | 新 worker，`delayTime` 3.6 秒 |
| active 那一小时的计费 | 3,353 秒，USD 0.01746 |
| 费率，active 与 flex 时段 | **每秒 USD 0.0000052 对 0.0000050–0.0000052** |

在这个 CPU 端点上没有看到 active worker 折扣。按 flex 计费不到一分钟的 6 个任务，被计了将近一整小时；只有在流量稳定、每个请求都需要热启动时才保留 active worker。

**在 GPU 端点上**（02-llm-chat 固定为 RTX A5000，21:00–22:00 KST），包括第一个在内的所有任务都在同一个热 worker 上运行，`delayTime` 0.12–0.14 秒，而 flex 冷启动为 11–29 秒。active 那一小时计费 3,419 秒、USD 0.713，**每秒 USD 0.0002085，与 flex 时段（0.0002085）相同**。这里同样没有 active worker 折扣；这一小时的费用是 6 个 flex 任务（USD 0.071）的十倍。

### 实验 10 — Flash

Flash 现在包含在主 SDK（`runpod` 2.x，CLI `rp`）中；独立包 `runpod-flash` 自 2026-10-29 起不再修复。一个带 `@app.queue(cpu="cpu3c-2-4", dependencies=["numpy"])` 装饰器的函数变成了普通的队列端点（2026-11-07）：

| | 结果 |
|---|---|
| `rp flash deploy` | 在本地解析依赖，上传 27.9 MB 产物，24 秒上线 |
| worker 镜像 | Runpod 的 `runpod/queue:py3.12-latest`，启动时 1.1 秒解压产物 |
| 首次调用，dev 会话 / 已部署 | `delayTime` 74.5 秒 / 7.9 秒 |
| 空闲 90 秒后 | 1.4–1.7 秒，FlashBoot 默认开启 |
| 普通 HTTP | 用 `{"input": {"n": 300}}` 调用 `/runsync`——即函数参数 |

<div class="warn" markdown="1">
**Flash 会把部署所用的 API 密钥复制到每个端点的模板 env（`RUNPOD_API_KEY`）中**，因此 worker 及其安装的每个依赖都能操作整个账户。该模板在 `undeploy` 和 `app delete` 之后仍保留了最多 90 分钟。请用可以吊销的密钥部署。执行超时默认也是关闭的：`input` 为空的任务一直处于 `IN_PROGRESS`，直到被取消。
</div>

### 实验 11 — 从 Hub 一键部署

**Hub → Serverless Repos → Faster Whisper → Deploy** 会把仓库构建到 Runpod 的镜像仓库并创建一个队列端点（最多 3 个 worker，FlashBoot 开启，执行超时 600 秒，模板 env 为空）。

<figure class="shot"><a href="{{ '/assets/img/serverless/hub-deploy-gpu-pools.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/hub-deploy-gpu-pools.webp' | relative_url }}" alt="Deploy Faster Whisper 对话框与 GPU 池；只勾选了 1.34 美元/小时的 24 GB PRO 池" loading="lazy" width="1140" height="1400"></a><figcaption>打开时的部署对话框：只勾选了 24 GB PRO 池（1.34 美元/小时）。"4 GPUs" 指池中的 GPU 型号数。</figcaption></figure>

| 2026-11-07，10 秒音频，RTX A4500 | `delayTime` | `executionTime` |
|---|---|---|
| 首次调用 / 空闲 90 秒后 | 8.9 / 9.5 秒 | 6.5 / 5.7 秒 |
| 热调用 | 0.09 秒 | 0.9 秒 |
| 切换到 `large-v3` | 0.09 秒 | 6.4 秒，之后 1.2 秒 |

除非需要，请取消预选的 PRO 池。worker 只保留一个已加载的模型，每次 `model` 变化都会换载，因此每个端点固定一个模型。

[在仓库中查看完整实验 →](https://github.com/litkhai/notes-on-runpod/tree/main/serverless)

</div>

<div class="lang" data-lang="ja" markdown="1">

## 日本語

Runpod Serverless は、コードをオートスケールする HTTP エンドポイントとして実行します。リクエストが届くと worker が起動し、ジョブを処理して終了します。課金は実行時間に対してのみです。

### ラボ

| ラボ | 状態 | 内容 |
|---|---|---|
| [01-hello-worker](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/01-hello-worker) | 準備済み | handler → ローカルテスト → Docker イメージ → デプロイ |
| [02-llm-chat](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/02-llm-chat) | 準備済み | GitHub から小型の instruct モデル、重みは Runpod のキャッシュモデルストアから |
| [03-vllm-endpoint](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/03-vllm-endpoint) | 2026-11-05 実行 | ビルド済みの `worker-vllm` イメージをスクリプトでデプロイ、OpenAI SDK クライアント |
| [04-load-balancer](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/04-load-balancer) | 2026-11-07 実行、2026-11-26 に REST v2 で作成 | ロードバランシング・エンドポイント上の HTTP サーバーワーカー、キュー型エンドポイントと遅延を比較 |
| [05-bulk-requests](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/05-bulk-requests) | 2026-11-07 実行 | Bulk Requests：専用ワーカー上のバッチを請求で確認 |
| [06-autoscaling](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/06-autoscaling) | 2026-11-07 実行 | Queue delay と Request count のスケーラー、ワーカーあたりの同時実行数 |
| [07-streaming](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/07-streaming) | 2026-11-07 実行 | `/stream` のチャンク遅延、`yield` 1 回のコスト、ジェネレーターと `/runsync` |
| [08-job-lifecycle](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/08-job-lifecycle) | 2026-11-07 実行 | ジョブの終わり方すべて：失敗、キャンセル、タイムアウト、期限切れ、パージ、リトライ |
| [09-active-workers](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/09-active-workers) | 2026-11-07 実行 | アクティブワーカー 1 つを 1 時間：コールドスタートと請求 |
| [10-flash](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/10-flash) | 2026-11-07 実行 | Flash（`runpod` 2.x、`rp flash`）：Dockerfile なしでデコレーター付き関数をデプロイ |
| [11-hub](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/11-hub) | 2026-11-07 実行 | Hub から Faster Whisper をワンクリックデプロイ：コンソールが作るもの、コールド・ウォーム呼び出し |

### モデルをどこに置くか

選択肢は 4 つです。普通は 3 つ目が答えで、4 つ目は SDK 1.12 で追加されました。

| 場所 | コールドスタート | イメージサイズ | ダウンロードは課金されるか |
|---|---|---|---|
| 実行時にダウンロード | 遅い、新しい worker ごと | 小さい | **される** |
| イメージに焼き込む | 速い | 巨大 | されないが、ビルドと pull が遅い |
| **Runpod キャッシュモデル** | 数秒 | 小さい | **されない** |
| **`VolumeCache`**（SDK 1.12+） | 初回以降は数秒 | 小さい | されない。代わりに network volume の料金がかかる |

エンドポイントの **Model** フィールドに Hugging Face ID を入れると、Runpod がホストの `/runpod-volume/huggingface-cache/hub` に重みをキャッシュし、そのホスト上の worker で共有します。コードは Git に、重みは Git の外に。両者は競合ではなく組み合わせる関係です。

重みがコールドスタートの問題になる理由と、これら 4 つの選択肢の背後にある一般的な手段（重みをイメージに入れない、`safetensors` で mmap する、ホストのキャッシュを温めておく、スナップショットから復元する）は [GPU と LLM の基礎 → 運用]({{ '/readings/gpu-llm-basics/#operations-ja' | relative_url }})にあります。

<figure class="shot"><a href="{{ '/assets/img/serverless/edit-model-field.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/edit-model-field.webp' | relative_url }}" alt="Edit endpoint フォーム：リビジョンまで固定した Hugging Face URL が入った Model 欄" loading="lazy" width="1400" height="998"></a><figcaption>Edit endpoint → <strong>Model</strong>（02-llm-chat）：コロンの後ろでリビジョンを固定した Hugging Face のリンク。この欄に相当する API はありません。その下には、Hugging Face トークン未設定時の警告が新たに出ます。</figcaption></figure>

**7B vLLM エンドポイントで測定（C32、2026-11-07）。** Model 欄を設定すると、4 回のコールドスタートすべてで重みのダウンロード工程がなくなりました。シャードはホストのキャッシュから 5–46 秒で読み込まれ、同じイメージの以前のコールドスタートは毎回まずダウンロードしていました（9.6–55.9 秒）。ただしコールドスタートのたびにコンテナは新しく作られ vLLM も再起動するため、`delayTime` はゼロではなく 86–130 秒に縮みました（[FINDINGS](https://github.com/litkhai/notes-on-runpod/blob/main/inference-characterization/FINDINGS.md)）。

network volume は役に立ちませんでした。重みを `/runpod-volume` に置くとコールドスタートは 138〜195 秒で、毎回ダウンロードするより長くかかりました（[Storage → モデルの重み]({{ '/readings/storage/#model-weights-ja' | relative_url }})、C35）。

<div class="warn" markdown="1">
handler はこれに合わせて書く必要があります。`HF_HUB_OFFLINE` は `huggingface_hub` が import されたときに読まれるので、`transformers` を import した後に設定しても黙って無視されます。キャッシュから配信しているつもりで、実際には課金されながらダウンロードしていることになります。
</div>

### 中核となる概念

**Handler**：`job` 辞書を受け取り、JSON シリアライズ可能な任意の値を返す関数です。`job["input"]` に呼び出し側の payload が入ります。`runpod.serverless.start({"handler": handler})` で制御を SDK に渡すと、SDK がジョブキューをポーリングし、ジョブごとに handler を呼び出します。

**コールドスタート**：ウォームな worker がないときに届いたリクエストは、まずイメージを pull してコンテナを起動しなければなりません。モデルのロードを handler の中ではなくモジュールスコープに置くべき理由がこれです。モジュールスコープは worker ごとに 1 回、handler はリクエストごとに 1 回実行されます。

**FlashBoot**：REST v2 ではオン・オフではなくモードです。`OFF`（仕様の既定値）、空きがあれば一時停止したワーカーを再開する `FLASHBOOT`、コンソールの説明ではアイドル GPU にワーカーを先に載せておく `PRIORITY_FLASHBOOT` があります。`PRIORITY_FLASHBOOT` は GPU・CPU の endpoint とも作成と更新で `400 Priority FlashBoot is enabled by Runpod sales` により拒否され（2026-11-24、[#119](https://github.com/litkhai/notes-on-runpod/issues/119)）、測定はしていません。

**エンドポイント API**

| ルート | 動作 |
|---|---|
| `POST /run` | 非同期。ジョブ `id` を返すので `/status/{id}` をポーリング |
| `POST /runsync` | 同期。ブロックして出力を返す。短いジョブに最適 |
| `GET /status/{id}` | ジョブの状態と結果 |

ベース URL は `https://api.runpod.ai/v2/{ENDPOINT_ID}` で、`Authorization: Bearer $RUNPOD_API_KEY` で認証します。

<figure class="shot"><a href="{{ '/assets/img/serverless/endpoint-quick-start.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/endpoint-quick-start.webp' | relative_url }}" alt="エンドポイントの Overview タブと /runsync の Quick start cURL" loading="lazy" width="1400" height="998"></a><figcaption>エンドポイントの Overview（02-llm-chat）：Quick start は <code>https://api.runpod.ai/v2/{ENDPOINT_ID}</code> に同じ <code>/runsync</code> 呼び出しを組み立て、下のパネルはエンドポイントのビルド元のリポジトリ、ブランチ、モデルを示します。</figcaption></figure>

### ラボ 01 — Hello Worker

```bash
cd serverless/01-hello-worker
uv venv --python 3.11 .venv
uv pip install --python .venv/bin/python -r requirements.txt

.venv/bin/python handler.py                 # runs test_input.json once
.venv/bin/python handler.py --rp_serve_api  # local API on :8000
```

ローカル API サーバーは、デプロイ済みエンドポイントとまったく同じ形を返します。

```json
{"id":"test-1bec00ea-…","status":"COMPLETED",
 "output":{"greeting":"Hello, Kee Hoon!","worker_id":"local"}}
```

<figure class="shot"><a href="{{ '/assets/img/serverless/hello-world-request.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/hello-world-request.webp' | relative_url }}" alt="01-hello-world の Requests タブと COMPLETED のジョブ" loading="lazy" width="1400" height="998"></a><figcaption>同じハンドラーを 01-hello-world としてデプロイし、エンドポイントの Requests タブから呼んだ結果、2026-11-07：同じ形で、CPU ワーカーの起動中に <code>delayTime</code> 3385 ms、<code>executionTime</code> 140 ms。</figcaption></figure>

続いてビルドします。platform フラグに注意してください。

```bash
docker build --platform linux/amd64 -t <user>/hello-worker:v1.0.0 .
```

<div class="warn" markdown="1">
Apple Silicon では `--platform linux/amd64` が必須です。Runpod の worker は amd64 で、arm64 イメージは役に立つログを何も出さずに起動に失敗します。

`:latest` は避けてください。Runpod はイメージをキャッシュするので、可変タグだと worker が前のビルドを配信し続けても、目に見える兆候がないことがあります。
</div>

### GitHub からのデプロイ

Runpod はリポジトリをクローンし、自分でイメージをビルドして自社のレジストリにホストできます。Docker Hub アカウントもエミュレーションビルドも不要です。このリポジトリではラボごとにディレクトリが分かれているので、**Dockerfile Path** を `/serverless/01-hello-worker/Dockerfile` に設定します。

<div class="warn" markdown="1">
**Build context を設定し、ビルドをトリガーする前に保存してください。** Runpod はコンテキストのデフォルトをリポジトリのルートにしており、メインのフォームは Dockerfile のパスしか尋ねないため、`COPY handler.py .` が `"/handler.py": not found` で失敗します。失敗したビルドログでは、コンテキストが最後の位置引数として現れます。

```
docker buildx build --file /app/<id>/temp/serverless/01-hello-worker/Dockerfile \
                    /app/<id>/temp          <- context
```

**Advanced settings → Build context** = `/serverless/01-hello-worker` で解決します。ビルドの成功で確認済みです。落とし穴は順序です。保存がまだ反映されていないうちに `git push` で始まったビルドは古い設定を使ってまったく同じように失敗するので、フィールドが壊れているように見えます。

こうすると各ラボが自己完結し、Runpod 自身のリポジトリと同じ形になります。`runpod-workers/*` は worker ごとに 1 リポジトリで Dockerfile をルートに置き、`runpod/containers` モノレポは bake ターゲットごとに `context = "official-templates/<name>"` を設定しています。組織内にルート基準の `COPY` パスを使っているものはありません。
</div>

<figure class="shot"><a href="{{ '/assets/img/serverless/edit-build-context.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/edit-build-context.webp' | relative_url }}" alt="Branch、Dockerfile path、Build context がある Repository configuration" loading="lazy" width="1400" height="998"></a><figcaption>既存のエンドポイントを編集するときの欄の場所：ブランチと Dockerfile パスの隣の <strong>Repository configuration → Build context</strong>（02-llm-chat）。</figcaption></figure>

<div class="note" markdown="1">
**再デプロイ：ドキュメントと観察が食い違います。** ドキュメントは変更が "won't automatically be pushed to your endpoint" であり、**GitHub release** が必要だとしています。実際には、接続したブランチへの push のたびにビルドが走ります。02-llm-chat には 2026-11-07 までに `main` へのマージごとに 1 つずつ、計 24 のリリースがあり、ワーカーのファイルを 1 つも変えていないマージも含まれます（下のスクリーンショット）。マージのたびに再ビルドと新しいリリースが起きると考えてください。以前のビルドは Builds タブからロールバックできます。

*"Could not find runpod.serverless.start() in your repo"* は、新しいリポジトリでは誤検知のことがあります。このチェックは GitHub のコード検索インデックスに依存しており、インデックスは遅れるためです。デプロイを止めるのは Dockerfile のチェックだけです。
</div>

<figure class="shot"><a href="{{ '/assets/img/serverless/github-releases.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/github-releases.webp' | relative_url }}" alt="02-llm-chat の Releases タブ：main へのマージごとに 1 リリース" loading="lazy" width="1400" height="998"></a><figcaption>Releases（02-llm-chat）、2026-11-07：リリース #24 は <code>inference-characterization/</code> のファイルしか変えていない PR #51 のマージです。</figcaption></figure>

**リポジトリ名を変えた後**（[#210](https://github.com/litkhai/notes-on-runpod/issues/210)）。連携は名前ではなくリポジトリそのものに従います。2026-12-14 に `litkhai/runpod-hols` は `litkhai/notes-on-runpod` になり、両エンドポイントとも改名のマージとその次のマージをビルドしてロールアウトしました。ビルドイメージ名は改名コミットそのもので `litkhai-runpod-hols-main-…` から `litkhai-notes-on-runpod-main-…` に変わりました（`GET /v2/serverless/{id}/builds`）。エンドポイントの **GitHub repository** 欄は旧名のまま表示・リンクし、GitHub がリダイレクトします。再接続は不要でした。2026-12-14 に読み取りのみで確認し、コンソールでは何も変更していません。

<figure class="shot"><a href="{{ '/assets/img/serverless/rename-repo-field.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/rename-repo-field.webp' | relative_url }}" alt="02-llm-chat のエンドポイント情報：GitHub repository は litkhai/runpod-hols のまま" loading="lazy" width="1568" height="124"></a><figcaption>改名後の 02-llm-chat、2026-12-14：<strong>GitHub repository</strong> 欄は旧名のままです。</figcaption></figure>

<figure class="shot"><a href="{{ '/assets/img/serverless/rename-builds.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/rename-builds.webp' | relative_url }}" alt="02-llm-chat の Builds タブ：改名のマージと次のマージが main からビルド" loading="lazy" width="1254" height="411"></a><figcaption>Builds（02-llm-chat）、同じ日：改名のマージと次のマージの両方がビルドされ、最新が有効です。</figcaption></figure>

### 稼働中のエンドポイントでの実測

GitHub からデプロイした ラボ 01、CPU worker、`workers_min = 0`：

| リクエスト | `delayTime` | `executionTime` |
|---|---|---|
| 初回（コールド） | 3,704 ms | 222 ms |
| ウォーム | 776–806 ms | 194–217 ms |
| 初回（コールド）、SDK 2.4.0（2026-11-25） | 2,285 ms | 145 ms |
| ウォーム、SDK 2.4.0 | 92–95 ms | 137–140 ms |

`delayTime` はキュー待ちと worker の起動、`executionTime` は handler です。handler は誤差程度で、初回リクエストのほぼすべてがコールドスタートです。これこそ `workers_min = 0` がコスト面で得て、レイテンシ面で支払うものです。

<figure class="shot"><a href="{{ '/assets/img/serverless/hello-world-metrics.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/hello-world-metrics.webp' | relative_url }}" alt="01-hello-world の Metrics タブ：7 リクエスト完了、実行時間のグラフ" loading="lazy" width="1400" height="998"></a><figcaption>2026-11-07 の再実行、7 リクエスト：コールドスタートの <code>delayTime</code> は 4,755 ms と 3,092 ms（ワーカーが 2 つ起動）、ウォームは 620–845 ms で、表と同じ形でした。Metrics タブがリクエストごとに描きます。</figcaption></figure>

<div class="warn" markdown="1">
**`{"input": {}}` は返ってきません。** 空の input オブジェクトは、0 バイトのレスポンスと `retries: 1` のまま 90 秒間止まり、再現性があります。handler のバグではありません。`{"input": {"other": 1}}` はまったく同じデフォルトの経路を通り、すぐに返ります。必ず少なくとも 1 つのキーを送ってください。

**`/runsync` は `IN_PROGRESS` を返すことがあります。** `output` 付きの `COMPLETED` が返る保証はないので、`/status/{id}` をポーリングできるようにしておいてください。
</div>

### API で見る endpoint の指標

REST v2 は、コンソールの **Metrics** タブの時系列と、endpoint ごとのワーカー・ビルド・リリースを返します。どの呼び出しも `serverless:read` だけで足ります。2026-11-24 に `01-hello-world` と `02-llm-chat` で読み取りました（[#104](https://github.com/litkhai/notes-on-runpod/issues/104)）。

| 呼び出し | 返すもの |
|---|---|
| `GET /v2/serverless/{id}/metrics/requests` | バケットごとのリクエスト・完了・失敗・リトライ数と、`delayTimeMs` / `executionTimeMs` の min、max、p70–p98、合計 |
| `…/metrics/cold-starts` | バケットごとの回数と `durationMs` のパーセンタイル |
| `…/metrics/workers` | バケットごとの idle、initializing、running、throttled、unhealthy |
| `GET /v2/serverless/{id}/workers` | 現在のワーカーのデータセンター、GPU タイプ、イメージ、endpoint バージョンと、状態別の数 |
| `…/builds`、`…/builds/{buildId}` | GitHub ビルド：コミット、ブランチ、イメージ、時刻 |
| `…/releases` | endpoint のバージョンごとのフィールド単位の `diff` と、その元になったビルド |

`interval` は `1m`、`5m`、`15m`、`30m`、`1h`、`6h`、`12h`、`1d` のいずれかです（`day` は 422）。既定の期間は直近 24 時間で、90 日前までさかのぼれます。

**数値はコンソールと一致します。** `01-hello-world` の 2026-11-07 は、API ではリクエスト 77、完了 77、実行時間の合計 17,044 ms、コールドスタート 11 回で合計 29,146 ms でした。同じ期間の Metrics タブは 77 / 77、17.04 s、11、29.15 s です。

<figure class="shot"><a href="{{ '/assets/img/serverless/metrics-tab-api-compare.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/metrics-tab-api-compare.webp' | relative_url }}" alt="01-hello-world の Metrics タブ、11 月 6 日〜9 日：リクエスト 77、完了 77、実行時間 17.04 s、コールドスタート 11 回" loading="lazy" width="1400" height="729"></a><figcaption>01-hello-world、Metrics タブ、2026-11-06〜11-09。<code>metrics/requests</code> と <code>metrics/cold-starts</code> と合計が同じ。</figcaption></figure>

うまくいかなかったこと：

- **ワーカーのログにはキーの GraphQL 権限が必要です。** `GET …/workers/{workerId}/logs`（Server-Sent Events）は、idle ワーカー、ジョブを実行中のワーカー（2026-11-24 の `01-hello-world` ジョブ 1 件）、ジョブ完了直後の同じワーカーのいずれにも 403 *Access to the requested resource was denied* を返しました。ほかの拒否と違い、スコープのメッセージではありません。REST *All resources* に GraphQL Read / Write と `api.runpod.ai` を加えた一時キーでは 200 になり、`system` の行（コンテナ作成、イメージの pull、`worker is ready`）が流れてきました。REST *All resources* だけのキーでは再び 403 でした。仕様には `serverless:read` しか書かれていません。GraphQL Read only は試していません。`source=container` は 12 秒以内に何も送りませんでした。
- **ビルドのログ。** builds の説明は `…/builds/{buildId}/logs` を指していますが、このパスは仕様になく 404 を返します。
- **ワーカー数が食い違います。** `/workers` は 5 つ（idle 4、initializing 1）を返し、コンソールの Workers タブは 2 つを表示しました。

### ラボ 02 — GitHub からデプロイした LLM チャット

ラボ 02 は `Qwen/Qwen2.5-1.5B-Instruct` を GitHub からデプロイし、重みはエンドポイントの **Model** フィールドで渡します。以下はすべて 2026-10-11 に実行したもので、完全な記録は[ラボの README](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/02-llm-chat#what-was-run) にあります。

**キャッシュはドキュメントに書かれたパスにあります。** ドキュメントと SDK が別の場所を挙げているため、handler は両方を調べて `cache_probe` の行をログに出します。中身があったのはドキュメントのパス `/runpod-volume/huggingface-cache/hub/models--Qwen--Qwen2.5-1.5B-Instruct/snapshots/989aa79…` でした。`/runpod/cache` は存在しませんでした。

| リクエスト（RTX A5000、idle timeout 5 s、FlashBoot オフ） | `delayTime` | `executionTime` |
|---|---|---|
| 最初のプロンプト | 12,142 ms | 1,259 ms |
| 同じプロンプトをもう一度 | 126 ms | 846 ms |
| `messages` 形式 | 133 ms | 305 ms |

12 s はコンテナの起動、import、2.37 s のモデルロード、SDK の fitness check を合わせたものです。イメージはすでにホスト上にありました。pull はビルドの直後に行われます。

<div class="warn" markdown="1">
**16 GB や 24 GB のプールで Blackwell GPU が割り当てられることがあります。** これらのプールには `NVIDIA RTX PRO 6000 Blackwell Server Edition MIG 1g.24gb` のスライス（sm_120）が含まれます。CUDA 12.6 の torch は sm_90 までなので、worker は `no kernel image is available for execution on the device` を出し、続いて `Worker is unhealthy, exiting.` となりました。同じイメージは RTX A5000 では問題なく動いていました。対処は CUDA 12.8 ベースの `pytorch/pytorch:2.9.1-cuda12.8-cudnn9-runtime` にし、さらにエンドポイントの最小 CUDA バージョンを 12.8 にして古いドライバが選ばれないようにすることです。このベースで、MIG スライス上でモデルがキャッシュから 1.49 s でロードされました。2026-11-26 からラボは `pytorch/pytorch:2.15.0-cuda13.2-cudnn9-runtime` とエンドポイントの CUDA 13.2 を使います。その日、これらのプールで Serverless の空きがある GPU はすべて CUDA 13.2 のみを報告し、イメージは RTX A4500 で動きました（[#143](https://github.com/litkhai/notes-on-runpod/issues/143)）。
</div>

<figure class="shot"><a href="{{ '/assets/img/serverless/edit-gpu-generations.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/edit-gpu-generations.webp' | relative_url }}" alt="Previous generation と Latest generation のタブに分かれた GPU configuration" loading="lazy" width="1400" height="998"></a><figcaption>コンソールはプールを <strong>Previous generation</strong> と <strong>Latest generation</strong>（「CUDA 12.8+ のイメージが必要」）に分けるようになりました。02-llm-chat はここで 16 GB と 24 GB を、Latest タブで 24 GB のプールを選んでいるため、"You selected GPUs from both generations" と警告が出ます。上で説明した状況そのものです。</figcaption></figure>

<div class="note" markdown="1">
**MIG タイプの固定には GraphQL が必要でした。** REST v1 は `gpuTypeIds` に MIG タイプを入れると拒否しました。GraphQL の `saveEndpoint` ミューテーションは、代わりにプールと除外リストを受け取ります。`gpuIds: "AMPERE_24,-NVIDIA RTX A5000,-NVIDIA L4,-NVIDIA GeForce RTX 3090"` で MIG スライスだけが残りました。REST v2 も同じ形の `gpu.pools` と `gpu.excludedTypes` を受け付けます（2026-11-24 に仕様を確認、再実行はしていません）。

**worker のログは終わりません。** `https://api.runpod.io/v2/serverless/{endpoint}/workers/{worker}/logs` は閉じないストリームとして応答するため、素の `curl` は止まったままになります。`curl -m 20` のようにクライアント側のタイムアウトを付け、届いた分を読んでください。
</div>

**`top_p` はサンプリングするときだけ渡します。** `temperature: 0` では handler は greedy デコーディングを行い、このとき `top_p` は効果がありません。transformers 5 は、呼び出し側が設定したが greedy デコーディングでは無視されるサンプリングフラグに警告を出すため、最初の handler は greedy リクエストのたびに `generation flags are not valid` をログに出していました。現在の handler は `temperature` > 0 のときだけ `temperature` と `top_p` を組み立てます。再ビルドした worker で `temperature: 0` のリクエストを実行したところ、`Started.` と `Finished.` の間にこの警告は出ませんでした。

### ラボ 03 — vLLM エンドポイント

ラボ 03 は Runpod のビルド済み `runpod/worker-v1-vllm:v2.33.0` と `Qwen/Qwen2.5-1.5B-Instruct` をスクリプトでデプロイし、OpenAI SDK で `https://api.runpod.ai/v2/<endpoint>/openai/v1` を呼び出します。2026-11-05 に RTX 4090、FlashBoot オン、v2.30.2 で実行し、2026-11-26 に v2.32.0（vLLM 0.34.0）で再実行しました。コールドスタート込みで 129 秒後にモデル一覧、チャット 1.0 秒、ストリームの最初のトークン 0.65 秒でした。2026-11-27 には Responses（`/openai/v1/responses`）と Anthropic Messages（`/openai/v1/messages`）のルートも、通常・ストリーミングともにそれぞれ約 1 秒で応答しました（[#162](https://github.com/litkhai/notes-on-runpod/issues/162)）。完全な記録は[ラボの README](https://github.com/litkhai/notes-on-runpod/tree/main/serverless/03-vllm-endpoint) にあります。2026-12-07 に v2.32.2 で：1 台の RTX 4090 worker でコールドスタートは 114、108、78 秒（最後は FlashBoot オフ）、ウォーム時は約 60 ms でした（[#174](https://github.com/litkhai/notes-on-runpod/issues/174)）。2026-12-14 に v2.33.0（vLLM 0.35.0）で：コールドスタート込みで 253 秒後にモデル一覧、チャット 1.1 秒、Responses と Anthropic Messages のルートも通常・ストリーミングともに再び応答しました（[#199](https://github.com/litkhai/notes-on-runpod/issues/199)）。

| worker が起動した後 | 結果 |
|---|---|
| `models.list()` | `['Qwen/Qwen2.5-1.5B-Instruct']` |
| チャット補完、40+20 トークン | 1.6 s |
| ストリーミング補完 | 最初のトークンまで 0.76 s |

<div class="warn" markdown="1">
**最初のコールドスタートは 15 分かかり、そのうち vLLM は 77 秒でした。** worker のログには、ホストにキャッシュ済みだったイメージのロードに 3 min 52 s、続いて `worker is ready` の後 `create container` まで何もログが出ない 10 min 14 s が記録されています。最初のリクエストは **7 min 12 s 後に HTTP 520** で返り、ジョブはキューに残ったまま、コンテナが起動した後のリトライに応答が返りました。この空白の間、`/health` は ready な worker を報告しており、`workersMax` 1 なのに worker が 3 つ存在していました。1 回の実行なので、原因は特定できていません。
</div>

<div class="note" markdown="1">
**テンプレートの削除は 1 時間半以上待つことがあります。** エンドポイントを削除した後、`DELETE /templates/{id}` は *"Template is still held by deleted endpoint …, which is pending cleanup"* と応答しました。メッセージには *"within about 90 minutes"* とありますが、2026-11-05 には、あるテンプレートは 86 分の時点でまだ拒否され 116 分で削除でき、別のものは 92 分で削除できました。ラボの `teardown.py` は id を保持し、再実行するよう案内します。
</div>

**REST v2 で再実行、2026-11-24**（[#123](https://github.com/litkhai/notes-on-runpod/issues/123)）：コールドスタート込みで 114 秒でモデル一覧が返り（11 月は 479.8 秒）、チャット 1.6 秒、ストリームの最初のトークン 0.77 秒で、テンプレートは endpoint と一緒にすぐ削除されました。

### ラボ 04 — ロードバランシング・エンドポイント

ロードバランシング・エンドポイントは `https://<id>.api.runpod.ai/<パス>` をワーカー内の普通の HTTP サーバーに直接送ります。ハンドラーもキューも runpod SDK もありません。プラットフォームはワーカーの `GET /ping`（起動中 204、準備完了で 200）を見てルーティング先を決めます。REST API では作れずコンソールで作成し（`POST /endpoints` に種別フィールドがない）、スケーリングはリクエスト数方式だけです。

| 2026-11-07 | ロードバランサー | キュー（01-hello-world） |
|---|---|---|
| コールドリクエスト、合計 | 38.6 秒、34.0 秒 | 4.7 秒、5.1 秒 |
| ウォームリクエスト | **0.34–0.75 秒** | 1.23–1.38 秒 |

<figure class="shot"><a href="{{ '/assets/img/serverless/lb-endpoint-overview.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/lb-endpoint-overview.webp' | relative_url }}" alt="エンドポイント URL と PORT・PORT_HEALTH の規約が見えるロードバランサー・エンドポイントの概要" loading="lazy" width="1400" height="998"></a><figcaption>ロードバランシング・エンドポイント：エンドポイントごとにホスト名が 1 つ、Requests の代わりに <strong>Test</strong> タブ、そしてワーカーの規約——<code>PORT</code> の HTTP サーバーと <code>PORT_HEALTH</code> の <code>/ping</code>。</figcaption></figure>

- **ウォーム呼び出しは 2〜4 倍速い**——キューもステータスの往復もありません。
- **コールド呼び出しは保留されたあと拒否されます：** 28〜33 秒後に HTTP 502 が返り、5 秒後の再試行は成功しました。キューに並ばないので、クライアントが再試行する必要があります。
- **レスポンスはアプリのもの**——`delayTime`、`executionTime`、`workerId` はありません。

ウォームなワーカーがあり、クライアントが再試行する、遅延に敏感な HTTP API に向きます。長いジョブや、ゼロからのスケールアップ中も落とせないリクエストはキューを使ってください。

### ラボ 05 — Bulk Requests

キュー型エンドポイントに **Bulk Requests** タブが加わりました。`/run` と同じ形の入力の配列を `POST /v2/<endpoint>/batch` に送って確定すると、24 時間以内に "on dedicated workers" で実行され、"billed at a discounted rate" で請求されるとされています。コンソールのバナーは "up to 30% off" です。

| 2026-11-07、01-hello-world（CPU） | 結果 |
|---|---|
| 30 件のバッチを 2 回 | 送信の 2〜4 分後にすべて完了 |
| 実行場所 | バッチごとに専用ワーカー 1 つ、リクエストは順番に処理 |
| バッチだけの時間帯の料金 | **毎秒 USD 0.0000050——通常リクエストと同じ** |
| 課金時間 | 30 件で 45 秒（1 件あたり 1.5 秒） |

この CPU エンドポイントでは料金の割引は見えませんでした。節約になったのは、30 件を 1 つのワーカーにまとめ、リクエストごとに起動やアイドルの時間を払わずに済んだ点です。

**GPU エンドポイントでは**（02-llm-chat を RTX A5000 に固定、Qwen2.5-1.5B、2026-11-07）、30 件のプロンプトのバッチが 1 つのワーカーで約 3 分で終わりました（`delayTime` 93〜133 秒、1 件 0.4〜1.0 秒）。その時間帯の請求は**毎秒 USD 0.000198 で、通常・アクティブワーカーの時間帯の 0.000209 より** 5% 低くなりました。その時間帯にはアクティブワーカー 2 分とコールドジョブ 1 件も含まれ、これらを通常料金で除くとバッチは約 8% 引きです。割引はあるものの、「最大 30%」には遠く及びません。

### ラボ 06 — オートスケーリングと同時実行

最大ワーカー 5 の CPU エンドポイントに 2 秒のジョブ 50 件を一度に送り、スケーラーの種類ごとに、さらにワーカーの `concurrency_modifier` を 4 に上げて比べました：

| スケーラー | 同時実行 | 使ったワーカー | すべて完了 |
|---|---|---|---|
| Queue delay、4 秒 | 1 | 5、すべて 2 秒以内 | 42.6 秒 |
| Request count、25 | 1 | 2、キューが 25 を切ると 1 つ停止 | 135.6 秒 |
| Request count、25 | 4 | 2 | 36.0 秒 |

- **Queue delay** はリクエストが待ち始めるとすぐ上限まで増やします。**Request count** は待機リクエスト N 件ごとにワーカー 1 つを、増やすときだけでなく減らすときも守るため、長い裾野を 1 つのワーカーが処理します。
- I/O 中心のハンドラーなら **同時実行の方が安い拡張** です。同じ 2 つのワーカーがほぼ 4 倍速く終えました。
- 1 件ずつ処理するワーカーは次のジョブを取るたびに約 1.3 秒を失い、`/health` が *idle* と表示していても、各ワーカーの最初のジョブは約 3 秒の起動時間を払いました。`/health` 自体も約 20 秒遅れていました。SDK 2.4.0 ではジョブ間の間隔が約 0.3 秒に縮みました（2 秒のジョブごとに 2.33 秒、同日の 1.12.0 の対照は 3.34 秒、2026-11-25、[#138](https://github.com/litkhai/notes-on-runpod/issues/138)）。

### ラボ 07 — ストリーミング

`return_aggregate_stream: True` のジェネレーター・ハンドラーを `/stream/<id>` で読みました（2026-11-07、CPU）：

| | チャンク 20 個 × 0.5 秒 | チャンク 200 個 × 20 ms |
|---|---|---|
| 最初のチャンク、ワーカー起動済み | 1.6〜1.7 秒 | 0.95 秒 |
| 最初のチャンク、ワーカー起動済み、SDK 2.4.0（2026-11-25） | 0.95〜1.06 秒 | 0.74〜0.84 秒 |
| 生成 → 受信、中央値 | 0.31〜0.37 秒 | 0.51〜0.55 秒 |
| ハンドラー時間 | 10 秒分に 11.1 秒 | **4 秒分に 13.0〜13.4 秒** |
| `/runsync` | 12.2 秒後にまとめて | 14.9 秒後にまとめて |

- `/stream` はロングポーリングです。呼び出しごとに新しいチャンクができ次第返ります。
- **`yield` のたびにジェネレーターが止まりました。** 2026-11-07 と 11-25 は約 45〜55 ms、2026-12-10 に CPU worker 5 台では**ホストによって 25〜110 ms** で、SDK 2.4.0 と 2.4.1 で同じでした（[#196](https://github.com/litkhai/notes-on-runpod/issues/196)）。毎秒 50 トークンを 1 つずつ yield するモデルは 45 ms でも毎秒 15 トークン以下に落ちます—トークンをまとめて yield してください。
- `/runsync` と最終の `/status` は終了後に全リストをまとめて返します。ストリーミングするのは `/stream` だけです。

### ラボ 08 — ジョブの終わり方

| ケース | `/status` の表示（2026-11-07） |
|---|---|
| ハンドラーが例外を送出 | `FAILED`；`error` に完全なトレースバック、ホスト名、ワーカー id |
| ハンドラーが `{"error": ...}` を返す | `FAILED`；`error` はその文字列 |
| `policy.executionTimeout` 5 秒 | 12.4 秒後に `FAILED`、`"executionTimeout exceeded"` |
| 実行中 / 待機中の `/cancel` | `CANCELLED`；実行中のジョブでは呼び出しに約 21 秒 |
| `/retry` | 同じ id が再実行；`/health` が `retried` を数える |
| `/purge-queue`、`policy.ttl` の期限切れ | 最終状態なし——ジョブは **404** を返す |
| 長い `/runsync` | 約 90 秒後に `IN_PROGRESS` と id を返す |
| 完了した `/run` の結果 | 約 30 分読めて、その後 404 |

クライアントは `error` を読んで 3 種類の `FAILED` を区別し、送信成功後の 404 は失われたジョブとして扱い、90 秒に近いジョブは `/runsync` から `/status` に切り替えるべきです。呼び出し側にトレースバックを見せたくなければ、ハンドラーで例外を捕まえてください。

### ラボ 09 — アクティブワーカー

`workersMin` 1 はリクエストの合間もワーカーを動かし続けます。ラボ 06 の CPU エンドポイントで 17:00〜18:00 KST にアクティブワーカーを 1 つ置き、10 分ごとに 1 秒のジョブを送りました。

| 2026-11-07、CPU 2 vCPU | 結果 |
|---|---|
| `workersMin` 1 の 2 分後の最初のジョブ | `delayTime` 4.4 秒：ワーカーはこの時点で起動 |
| 続く 5 ジョブ | 同じワーカー、`delayTime` 0.09 秒 |
| `workersMin` 0 に戻した後のジョブ | 新しいワーカー、`delayTime` 3.6 秒 |
| アクティブな 1 時間の請求 | 3,353 秒、USD 0.01746 |
| 料金、アクティブ vs flex の時間帯 | **毎秒 USD 0.0000052 対 0.0000050〜0.0000052** |

この CPU エンドポイントではアクティブワーカーの割引は見えませんでした。flex なら 1 分未満の 6 ジョブがほぼ 1 時間分請求されたので、アクティブワーカーはすべてのリクエストにウォームスタートが必要な安定したトラフィックにだけ置いてください。

**GPU エンドポイントでは**（02-llm-chat を RTX A5000 に固定、21:00〜22:00 KST）、最初を含むすべてのジョブが同じウォームワーカーで `delayTime` 0.12〜0.14 秒で動きました。flex のコールドは 11〜29 秒です。アクティブな 1 時間は 3,419 秒、USD 0.713 が請求され、**毎秒 USD 0.0002085 で flex の時間帯（0.0002085）と同じでした。** ここでもアクティブワーカーの割引はなく、1 時間の費用は flex ジョブ 6 件（USD 0.071）の 10 倍でした。

### ラボ 10 — Flash

Flash は今やメイン SDK（`runpod` 2.x、CLI `rp`）に含まれています。単体パッケージ `runpod-flash` は 2026-10-29 以降修正されません。`@app.queue(cpu="cpu3c-2-4", dependencies=["numpy"])` を付けた関数が普通のキュー型エンドポイントになりました（2026-11-07）：

| | 結果 |
|---|---|
| `rp flash deploy` | 依存関係をローカルで解決し、27.9 MB のアーティファクトをアップロード、24 秒で稼働 |
| ワーカーイメージ | Runpod の `runpod/queue:py3.12-latest`、起動時に 1.1 秒でアーティファクトを展開 |
| 最初の呼び出し、dev セッション / デプロイ済み | `delayTime` 74.5 秒 / 7.9 秒 |
| 90 秒アイドル後 | 1.4〜1.7 秒、FlashBoot はデフォルトでオン |
| 素の HTTP | `{"input": {"n": 300}}` で `/runsync`——関数の引数 |

<div class="warn" markdown="1">
**Flash はデプロイに使った API キーを各エンドポイントのテンプレート env（`RUNPOD_API_KEY`）にコピーします。** ワーカーとそれがインストールするすべての依存関係がアカウント全体を操作できます。テンプレートは `undeploy` と `app delete` の後も最大 90 分残りました。失効できるキーでデプロイしてください。実行タイムアウトもデフォルトでオフで、空の `input` のジョブはキャンセルするまで `IN_PROGRESS` のままでした。
</div>

### ラボ 11 — Hub からワンクリックデプロイ

**Hub → Serverless Repos → Faster Whisper → Deploy** はリポジトリを Runpod のレジストリにビルドし、キュー型エンドポイントを作ります（最大ワーカー 3、FlashBoot オン、実行タイムアウト 600 秒、テンプレート env は空）。

<figure class="shot"><a href="{{ '/assets/img/serverless/hub-deploy-gpu-pools.webp' | relative_url }}"><img src="{{ '/assets/img/serverless/hub-deploy-gpu-pools.webp' | relative_url }}" alt="GPU プールのある Deploy Faster Whisper ダイアログ。1.34 ドル/時の 24 GB PRO プールだけが選択" loading="lazy" width="1140" height="1400"></a><figcaption>開いた直後のデプロイダイアログ：24 GB PRO プール（1.34 ドル/時）だけが選択されている。「4 GPUs」はプール内の GPU 種類の数。</figcaption></figure>

| 2026-11-07、10 秒の音声、RTX A4500 | `delayTime` | `executionTime` |
|---|---|---|
| 最初の呼び出し / 90 秒アイドル後 | 8.9 / 9.5 秒 | 6.5 / 5.7 秒 |
| ウォーム | 0.09 秒 | 0.9 秒 |
| `large-v3` に切り替え | 0.09 秒 | 6.4 秒、次は 1.2 秒 |

必要でなければ、事前選択された PRO プールを外してください。ワーカーはモデルを 1 つだけ載せ、`model` が変わるたびに入れ替えるので、エンドポイントごとにモデルを 1 つに固定してください。

[リポジトリでラボ全体を見る →](https://github.com/litkhai/notes-on-runpod/tree/main/serverless)

</div>
