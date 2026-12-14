# Serverless Track

[English](#english) | [한국어](#한국어)

---

## English

Runpod Serverless runs your code as an **autoscaling HTTP endpoint**. Workers spin up when a request arrives, process the job, and spin down. You are billed only for execution time.

### 📚 Labs

| Lab | Status | Contents |
|---|---|---|
| [01-hello-worker](./01-hello-worker) | ✅ Ready | handler → local test → Docker image → endpoint deploy |
| [02-llm-chat](./02-llm-chat) | ✅ Ready | Small instruct model, deployed from GitHub, weights from Runpod's cached-model store |
| [03-vllm-endpoint](./03-vllm-endpoint) | ✅ Run 2026-11-05 | Prebuilt `worker-vllm` image deployed from a script, OpenAI SDK client |
| [04-load-balancer](./04-load-balancer) | ✅ Run 2026-11-07 | HTTP-server worker on a load-balancing endpoint, latency against a queue endpoint |
| [05-bulk-requests](./05-bulk-requests) | ✅ Run 2026-11-07 | Bulk Requests: batches on a dedicated worker, checked against billing |
| [06-autoscaling](./06-autoscaling) | ✅ Run 2026-11-07 | Queue delay vs request count scalers, per-worker concurrency |
| [07-streaming](./07-streaming) | ✅ Run 2026-11-07 | `/stream` chunk latency, the cost of each `yield`, `/runsync` with a generator |
| [08-job-lifecycle](./08-job-lifecycle) | ✅ Run 2026-11-07 | Every way a job ends: failed, cancelled, timed out, expired, purged, retried |
| [09-active-workers](./09-active-workers) | ✅ Run 2026-11-07 | One active worker for an hour: cold starts and billing |
| [10-flash](./10-flash) | ✅ Run 2026-11-07 | Flash (`runpod` 2.x, `rp flash`): a decorated function deployed without a Dockerfile |
| [11-hub](./11-hub) | ✅ Run 2026-11-07 | One-click Faster Whisper from the Hub: what the console creates, cold and warm calls |

### Where the model lives

Four options. The third is the usual answer; the fourth arrived in SDK 1.12.

| Where | Cold start | Image size | Download billed? |
|---|---|---|---|
| Downloaded at runtime | Slow, every new worker | Small | **Yes** |
| Baked into the image | Fast | Huge | No, but builds and pulls are slow |
| **Runpod cached model** | Seconds | Small | **No** |
| **`VolumeCache`** (SDK 1.12+) | Seconds after the first | Small | No — a network volume you pay for |

Set the endpoint's **Model** field to a Hugging Face ID and Runpod caches the weights on the host at `/runpod-volume/huggingface-cache/hub`, shared by every worker there. Code stays in Git, weights stay out of it. Works with public, gated (token required) and private-on-Hugging-Face models; a private model hosted elsewhere has to be baked in.

Note that the handler must be written for it — `HF_HUB_OFFLINE` is read at import time, so it has to be set before `transformers` is imported. See [`02-llm-chat/handler.py`](./02-llm-chat/handler.py).

### Core Concepts

**Handler** — a function taking a `job` dict and returning any JSON-serializable value. `job["input"]` holds the caller's payload. `runpod.serverless.start({"handler": handler})` hands control to the SDK, which polls the job queue and invokes your handler per job.

Two return keys are **control signals, not data**: `error` marks the job FAILED, and `refresh_worker` recycles the worker afterwards. Full details, all verified against the SDK source and by running it — streaming generators, `concurrency_modifier`, `progress_update`, the input validator, the 20 MB return limit — are in **[sdk/worker.md](../sdk/worker.md)**.

**Cold start** — a request arriving with no warm worker must pull the image and start the container first. This is why model loading belongs at module scope, not inside the handler: module scope runs once per worker, the handler runs once per request.

**FlashBoot** — in REST v2 a mode, not a switch: `OFF` (the spec default), `FLASHBOOT`, which resumes a paused worker when one is free, or `PRIORITY_FLASHBOOT`, which the console describes as loading workers onto idle GPUs ahead of time. `PRIORITY_FLASHBOOT` is refused on create and on update for GPU and CPU endpoints alike — `400 Priority FlashBoot is enabled by Runpod sales` (2026-11-24, [#119](https://github.com/litkhai/notes-on-runpod/issues/119)) — so it was not measured.

**Endpoint API** — three routes matter:

| Route | Behaviour |
|---|---|
| `POST /run` | Async. Returns a job `id` immediately; poll `/status/{id}` |
| `POST /runsync` | Sync. Blocks until done and returns the output. Best for short jobs |
| `GET /status/{id}` | Job status and result |

Base URL is `https://api.runpod.ai/v2/{ENDPOINT_ID}`, authenticated with `Authorization: Bearer $RUNPOD_API_KEY`.

**Worker counts** — Active Workers stay warm and are billed continuously; Max Workers caps scale-out. Keep Active at 0 for labs.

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

What did not work:

- **Worker logs need GraphQL access on the key.** `GET …/workers/{workerId}/logs` (Server-Sent Events) answered 403 *Access to the requested resource was denied* — not the scope message other refusals carry — for idle workers, for the worker running a job (one `01-hello-world` job, 2026-11-24) and for it again after the job completed. The same call with a temporary key holding REST *All resources* plus GraphQL Read / Write and `api.runpod.ai` returned 200 and streamed `system` lines (container create, image pull, `worker is ready`); with REST *All resources* alone it was 403 again. The spec lists only `serverless:read`. GraphQL Read only was not tried. `source=container` sent nothing within 12 s.
- **Build logs.** The builds description points to `…/builds/{buildId}/logs`; the path is not in the spec and returns 404.
- **Worker counts differ.** `/workers` listed five (four idle, one initializing) where the console's Workers tab showed two.

### Adding a New Lab

Each lab is a **self-contained worker directory**. Its `Dockerfile` uses bare `COPY` paths, so the folder can be copied elsewhere and still build. Nothing references the repo root.

```
serverless/NN-name/
├── Dockerfile          # COPY requirements.txt .   (no path prefix)
├── handler.py
├── requirements.txt
├── test_input.json
├── .dockerignore       # keeps .venv out of the build context
└── .runpod/            # hub.json, tests.json
```

When deploying, point Runpod at it with **two** settings — the second is the one people miss:

| Console field | Value |
|---|---|
| Dockerfile path | `/serverless/NN-name/Dockerfile` |
| **Advanced settings → Build context** | `/serverless/NN-name` |

Runpod defaults the build context to the repo root, so without the second field a nested Dockerfile fails with `"/handler.py": not found`. **Save the setting before triggering a build** — a build that a `git push` kicks off while the save is still in flight uses the old config and fails identically, which makes the field look broken.

This mirrors how Runpod organises its own code, and is why the labs do not use repo-root-relative `COPY` paths:

| Repo | Approach |
|---|---|
| [`runpod-workers/*`](https://github.com/orgs/runpod-workers/repositories) | One repo per worker, `Dockerfile` at the root. Checked six — all identical |
| [`runpod/containers`](https://github.com/runpod/containers) | Monorepo. `docker-bake.hcl` sets `context = "official-templates/<name>"` per target; Dockerfiles use bare `COPY`, and cross-directory files arrive via `COPY --from=<named-context>` |

So the scaling answer is simply: a new lab changes nothing structurally. It gets its own directory, its own bare-path Dockerfile, and its own Build context value at deploy time.

### 🔍 Review of the Official Reference Repo

Lab 01 is based on [`runpod-workers/worker-template`](https://github.com/runpod-workers/worker-template). Reviewed 2026-08. The upstream template is 5 files: `handler.py`, `requirements.txt`, `Dockerfile`, `test_input.json`, and `.runpod/{hub,tests}.json`.

It is a sound scaffold, but a few things were adjusted for this lab:

| Item | Upstream | Here | Why |
|---|---|---|---|
| SDK version | `runpod~=1.7.9` | `runpod~=1.12.0` | 1.7.9 is well behind the current release |
| Base image | `runpod/base:0.6.3-cuda11.8.0` | `python:3.11-slim` | Hello-world does no GPU work. The CUDA base is multi-GB; slim builds to **106MB in ~3s**. The [official Get Started guide](https://docs.runpod.io/serverless/get-started) also uses `python:3.10-slim`. Swap to the CUDA base when you add a real model |
| Handler return | `str` | `dict` | Returns `worker_id` alongside the greeting so you can observe cold starts and scale-out |
| Copy instruction | `ADD handler.py .` | `COPY handler.py .` | `ADD` has URL/archive-extraction side effects; `COPY` is correct for a plain local file |
| `hub.json` `runsOn` | `GPU` | `CPU` | No GPU is needed, and CPU workers are cheaper to test with |
| `tests.json` | 1 test | 2 tests | Added a case that exercises the `"World"` default. It sends `{"unused": true}` rather than `{}` — an empty input object never returns |

**An upstream documentation bug:** the template README states *"It copies your `src` directory into the image."* There is no `src/` directory — the Dockerfile does `ADD handler.py .`. Ignore that line.

Also note `.runpod/hub.json` and `.runpod/tests.json` are only used when publishing to the [Runpod Hub](https://www.runpod.io/product/runpod-hub). They are harmless to keep and are included here for reference; the labs do not require publishing.

### Other Referenced Resources

| Resource | Notes |
|---|---|
| [runpod/runpod-python](https://github.com/runpod/runpod-python) | SDK. v1.12.0, `requires-python >=3.10`. Source of the `--rp_serve_api` local server |
| [Serverless Get Started](https://docs.runpod.io/serverless/get-started) | The 9-step official tutorial Lab 01 follows |
| [GitHub integration](https://docs.runpod.io/serverless/github-integration) | Runpod builds the image and hosts it in its own registry — no Docker Hub, no emulated builds on Apple Silicon. Docs say redeploying requires a **GitHub release**; in testing a plain push also triggered builds, but only before the endpoint had a successful build |
| [runpod-workers/worker-vllm](https://github.com/runpod-workers/worker-vllm) | Reference for Lab 02 |
| [runpod/containers](https://github.com/runpod/containers/tree/main/official-templates/base) | What is actually inside `runpod/base` |

---

## 한국어

Runpod Serverless 는 코드를 **오토스케일 HTTP 엔드포인트**로 실행합니다. 요청이 들어오면 워커가 뜨고, 작업을 처리한 뒤 내려갑니다. 과금은 실행된 시간에 대해서만 발생합니다.

### 📚 실습 목록

| 실습 | 상태 | 내용 |
|---|---|---|
| [01-hello-worker](./01-hello-worker) | ✅ 준비됨 | handler → 로컬 테스트 → Docker 이미지 → 엔드포인트 배포 |
| [02-llm-chat](./02-llm-chat) | ✅ 준비됨 | 소형 instruct 모델, GitHub 연동 배포, 가중치는 Runpod 모델 캐시에서 |
| [03-vllm-endpoint](./03-vllm-endpoint) | ✅ 2026-11-05 실행 | 미리 빌드된 `worker-vllm` 이미지를 스크립트로 배포, OpenAI SDK 클라이언트 |
| [04-load-balancer](./04-load-balancer) | ✅ 2026-11-07 실행 | 로드밸런싱 엔드포인트의 HTTP 서버 워커, 큐 엔드포인트와 지연 비교 |
| [05-bulk-requests](./05-bulk-requests) | ✅ 2026-11-07 실행 | Bulk Requests: 전용 워커의 배치, 청구 내역으로 확인 |
| [06-autoscaling](./06-autoscaling) | ✅ 2026-11-07 실행 | Queue delay 와 Request count 스케일러, 워커당 동시성 |
| [07-streaming](./07-streaming) | ✅ 2026-11-07 실행 | `/stream` 청크 지연, `yield` 한 번의 비용, 제너레이터와 `/runsync` |
| [08-job-lifecycle](./08-job-lifecycle) | ✅ 2026-11-07 실행 | 작업이 끝나는 모든 방식: 실패, 취소, 시간 초과, 만료, purge, 재시도 |
| [09-active-workers](./09-active-workers) | ✅ 2026-11-07 실행 | 활성 워커 하나를 한 시간: 콜드 스타트와 청구 |
| [10-flash](./10-flash) | ✅ 2026-11-07 실행 | Flash (`runpod` 2.x, `rp flash`): Dockerfile 없이 데코레이터 함수를 배포 |
| [11-hub](./11-hub) | ✅ 2026-11-07 실행 | Hub 에서 Faster Whisper 원클릭 배포: 콘솔이 만드는 것, 콜드·웜 호출 |

### 모델은 어디에 두는가

Lab 02 의 진짜 주제입니다. 선택지는 셋이고, 보통 세 번째가 정답입니다.

| 위치 | 콜드 스타트 | 이미지 크기 | 다운로드 과금 |
|---|---|---|---|
| 런타임 다운로드 | 느림, 새 워커마다 | 작음 | **있음** |
| 이미지에 굽기 | 빠름 | 매우 큼 | 없음, 대신 빌드·pull 이 느림 |
| **Runpod 모델 캐시** | 수 초 | 작음 | **없음** |
| **`VolumeCache`** (SDK 1.12+) | 첫 회 이후 수 초 | 작음 | 없음 — 대신 네트워크 볼륨 비용 |

엔드포인트의 **Model** 필드에 Hugging Face ID 를 넣으면 Runpod 이 호스트의 `/runpod-volume/huggingface-cache/hub` 에 가중치를 캐시하고, 그 호스트의 모든 워커가 공유합니다. 코드는 Git 에, 가중치는 Git 밖에 둡니다. public, gated(토큰 필요), Hugging Face 상의 private 모델까지 지원하며, 다른 곳에 있는 private 모델은 이미지에 구워야 합니다.

단, 핸들러를 여기에 맞춰 작성해야 합니다. `HF_HUB_OFFLINE` 는 import 시점에 읽히므로 `transformers` 를 import 하기 전에 설정해야 합니다. [`02-llm-chat/handler.py`](./02-llm-chat/handler.py) 참조.

### 핵심 개념

**Handler** — `job` 딕셔너리를 받아 JSON 직렬화 가능한 값을 반환하는 함수입니다. 호출자가 보낸 payload 는 `job["input"]` 에 들어옵니다. `runpod.serverless.start({"handler": handler})` 를 호출하면 SDK 가 제어권을 가져가 작업 큐를 폴링하면서 작업마다 handler 를 실행합니다.

반환값의 키 두 개는 **데이터가 아니라 제어 신호**입니다. `error` 는 작업을 실패로 표시하고, `refresh_worker` 는 작업 후 워커를 재활용합니다. 스트리밍 제너레이터, `concurrency_modifier`, `progress_update`, 입력 검증기, 20MB 반환 제한까지 SDK 소스와 실행으로 확인한 전체 내용은 **[sdk/worker.md](../sdk/worker.md)** 에 있습니다.

**콜드 스타트(Cold start)** — 워밍된 워커가 없는 상태에서 요청이 들어오면 이미지를 받고 컨테이너를 띄우는 시간이 먼저 필요합니다. 모델 로딩을 handler 안이 아니라 모듈 스코프에 둬야 하는 이유가 이것입니다. 모듈 스코프는 워커당 1회, handler 는 요청당 1회 실행됩니다.

**FlashBoot** — REST v2 에서는 켜고 끄는 값이 아니라 모드입니다. `OFF` (스펙 기본값), 여유 워커가 있으면 멈춰 둔 워커를 되살리는 `FLASHBOOT`, 콘솔 설명상 유휴 GPU 에 워커를 미리 올려 두는 `PRIORITY_FLASHBOOT`. `PRIORITY_FLASHBOOT` 는 GPU·CPU 엔드포인트 모두 생성과 변경에서 `400 Priority FlashBoot is enabled by Runpod sales` 로 거부되어 (2026-11-24, [#119](https://github.com/litkhai/notes-on-runpod/issues/119)) 측정하지 못했습니다.

**엔드포인트 API** — 주요 경로는 세 개입니다.

| 경로 | 동작 |
|---|---|
| `POST /run` | 비동기. 즉시 작업 `id` 반환, `/status/{id}` 로 폴링 |
| `POST /runsync` | 동기. 완료까지 대기 후 결과 반환. 짧은 작업에 적합 |
| `GET /status/{id}` | 작업 상태 및 결과 조회 |

기본 URL 은 `https://api.runpod.ai/v2/{ENDPOINT_ID}` 이고, `Authorization: Bearer $RUNPOD_API_KEY` 로 인증합니다.

**워커 수 설정** — Active Worker 는 상시 워밍 상태로 유지되어 계속 과금되고, Max Worker 는 스케일아웃 상한입니다. 실습에서는 Active 를 0 으로 둡니다.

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

안 된 것:

- **워커 로그는 키에 GraphQL 권한이 있어야 합니다.** `GET …/workers/{workerId}/logs` (Server-Sent Events) 는 idle 워커, 작업을 실행 중인 워커 (2026-11-24 `01-hello-world` 작업 1건), 작업이 끝난 직후의 같은 워커 모두에 403 *Access to the requested resource was denied* 를 돌려줬습니다. 다른 거부와 달리 범위 메시지가 아닙니다. REST *All resources* 에 GraphQL Read / Write 와 `api.runpod.ai` 까지 준 임시 키로는 200 과 함께 `system` 줄 (컨테이너 생성, 이미지 pull, `worker is ready`) 이 흘러나왔고, REST *All resources* 만 준 키로는 다시 403 이었습니다. 스펙에는 `serverless:read` 만 적혀 있습니다. GraphQL Read only 는 시도하지 않았습니다. `source=container` 는 12초 안에 아무것도 보내지 않았습니다.
- **빌드 로그.** builds 설명은 `…/builds/{buildId}/logs` 를 가리키지만, 그 경로는 스펙에 없고 404 를 돌려줍니다.
- **워커 수가 다릅니다.** `/workers` 는 다섯 (idle 넷, initializing 하나) 을, 콘솔 Workers 탭은 둘을 보여줬습니다.

### 새 실습 추가하기

각 실습은 **자체 완결적인 워커 디렉토리**입니다. `Dockerfile` 이 접두사 없는 `COPY` 경로를 쓰므로 폴더를 다른 곳으로 복사해도 그대로 빌드됩니다. 저장소 루트를 참조하는 곳이 없습니다.

```
serverless/NN-name/
├── Dockerfile          # COPY requirements.txt .   (경로 접두사 없음)
├── handler.py
├── requirements.txt
├── test_input.json
├── .dockerignore       # .venv 가 빌드 컨텍스트에 들어가지 않게
└── .runpod/            # hub.json, tests.json
```

배포할 때는 **두 개**의 설정으로 Runpod 에 위치를 알려줍니다. 두 번째를 빠뜨리기 쉽습니다.

| 콘솔 필드 | 값 |
|---|---|
| Dockerfile path | `/serverless/NN-name/Dockerfile` |
| **Advanced settings → Build context** | `/serverless/NN-name` |

Runpod 은 빌드 컨텍스트 기본값이 저장소 루트라, 두 번째 필드가 없으면 하위 디렉토리의 Dockerfile 이 `"/handler.py": not found` 로 실패합니다. **빌드를 트리거하기 전에 설정을 저장하세요.** 저장이 반영되기 전에 `git push` 로 시작된 빌드는 이전 설정을 쓰므로 똑같이 실패하고, 필드가 고장난 것처럼 보입니다.

이는 Runpod 이 자기 코드를 구성하는 방식과 같으며, 실습들이 루트 기준 `COPY` 경로를 쓰지 않는 이유입니다.

| 저장소 | 방식 |
|---|---|
| [`runpod-workers/*`](https://github.com/orgs/runpod-workers/repositories) | 워커마다 저장소를 따로 두고 `Dockerfile` 을 루트에. 6개 확인, 전부 동일 |
| [`runpod/containers`](https://github.com/runpod/containers) | 모노레포. `docker-bake.hcl` 이 타겟마다 `context = "official-templates/<name>"` 지정. Dockerfile 은 접두사 없는 `COPY` 를 쓰고, 디렉토리를 넘나드는 파일은 `COPY --from=<named-context>` 로 가져옴 |

정리하면 확장에 대한 답은 간단합니다. 새 실습이 추가돼도 구조적으로 바뀌는 것은 없습니다. 디렉토리 하나, 접두사 없는 Dockerfile 하나, 그리고 배포 시점의 Build context 값 하나면 됩니다.

### 🔍 참조 공식 리포 검토

Lab 01 은 [`runpod-workers/worker-template`](https://github.com/runpod-workers/worker-template) 를 기반으로 합니다. 2026-08 기준으로 검토했습니다. 원본 템플릿은 `handler.py`, `requirements.txt`, `Dockerfile`, `test_input.json`, `.runpod/{hub,tests}.json` 총 5개 파일입니다.

스캐폴드 자체는 견실하지만, 이 실습에 맞게 몇 가지를 조정했습니다.

| 항목 | 원본 | 이 저장소 | 이유 |
|---|---|---|---|
| SDK 버전 | `runpod~=1.7.9` | `runpod~=1.12.0` | 1.7.9 는 현재 릴리스보다 상당히 뒤처짐 |
| 베이스 이미지 | `runpod/base:0.6.3-cuda11.8.0` | `python:3.11-slim` | hello-world 는 GPU 연산이 없음. CUDA 베이스는 수 GB 인 반면 slim 은 **106MB, 약 3초**에 빌드됨. [공식 Get Started 가이드](https://docs.runpod.io/serverless/get-started)도 `python:3.10-slim` 을 사용. 실제 모델을 올릴 때 CUDA 베이스로 교체 |
| handler 반환값 | `str` | `dict` | 인사말과 함께 `worker_id` 를 반환해 콜드 스타트와 스케일아웃을 관찰 가능하게 함 |
| 복사 명령 | `ADD handler.py .` | `COPY handler.py .` | `ADD` 는 URL 다운로드·압축 해제 부수효과가 있음. 단순 로컬 파일에는 `COPY` 가 맞음 |
| `hub.json` 의 `runsOn` | `GPU` | `CPU` | GPU 가 필요 없고 CPU 워커가 테스트 비용이 저렴함 |
| `tests.json` | 테스트 1개 | 테스트 2개 | `"World"` 기본값 경로를 검증하는 케이스 추가. `{}` 는 응답이 오지 않으므로 `{"unused": true}` 를 보냄 |

**원본 문서 오류:** 템플릿 README 에 *"It copies your `src` directory into the image"* 라고 적혀 있지만, `src/` 디렉토리는 존재하지 않고 Dockerfile 은 `ADD handler.py .` 를 수행합니다. 해당 문장은 무시하면 됩니다.

또한 `.runpod/hub.json` 과 `.runpod/tests.json` 은 [Runpod Hub](https://www.runpod.io/product/runpod-hub) 에 게시할 때만 사용됩니다. 그대로 둬도 무해하며 참고용으로 포함해 두었습니다. 실습에서 게시 과정은 필요하지 않습니다.

### 기타 참조 리소스

| 리소스 | 비고 |
|---|---|
| [runpod/runpod-python](https://github.com/runpod/runpod-python) | SDK. v1.12.0, `requires-python >=3.10`. `--rp_serve_api` 로컬 서버 제공 |
| [Serverless Get Started](https://docs.runpod.io/serverless/get-started) | Lab 01 이 따르는 9단계 공식 튜토리얼 |
| [GitHub integration](https://docs.runpod.io/serverless/github-integration) | Runpod 이 이미지를 빌드해 자체 레지스트리에 보관. Docker Hub 불필요, Apple Silicon 에뮬레이션 빌드도 회피. 문서상 재배포에는 **GitHub 릴리스**가 필요. 실제로는 일반 푸시도 빌드를 트리거했지만 성공한 빌드가 없던 시점에서만 확인됨 |
| [runpod-workers/worker-vllm](https://github.com/runpod-workers/worker-vllm) | Lab 02 참조용 |
| [runpod/containers](https://github.com/runpod/containers/tree/main/official-templates/base) | `runpod/base` 이미지 내부 구성 |
