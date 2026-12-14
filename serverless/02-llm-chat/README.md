# Lab 02 — LLM Chat Worker

[English](#english) | [한국어](#한국어)

---

## English

**Goal:** serve a small instruct model on Serverless, deployed from GitHub, with the weights supplied by Runpod's cached-model store instead of the container image.

**Time:** ~30 minutes · **Cost:** GPU seconds only while a request is running

### Why this lab exists

Lab 01 taught the deploy loop, but a hello-world handler cannot show the thing that actually matters in Serverless: **where the model lives, and who pays for loading it.** This lab makes that visible.

| | Lab 01 | Lab 02 |
|---|---|---|
| Image | `python:3.11-slim`, 106MB | PyTorch CUDA runtime, ~4GB |
| Model | none | `Qwen/Qwen2.5-1.5B-Instruct`, not in the image |
| Deploy | Docker Hub or GitHub | GitHub |
| Teaches | handler, job, endpoint | cached models, cold start, module-scope loading |

### The key idea — where a model can live

| Where | Cold start | Image size | Download billed? |
|---|---|---|---|
| Downloaded at runtime | Slow, every new worker | Small | **Yes** — you pay while it downloads |
| Baked into the image | Fast | Huge | No, but builds and pulls are slow |
| **Runpod cached model** | Seconds | Small | **No** |
| **`VolumeCache`** (SDK 1.12+) | Seconds after the first | Small | No — a network volume you pay for |

Runpod's docs are explicit: *"You aren't billed for worker time while your model is being downloaded."* Workers on the same host share one copy. That is why this repo puts **code in Git and weights in the Model field** — they are not alternatives, they compose.

Cached models work with public, gated (supply a Hugging Face token) and private-but-on-Hugging-Face models. A private model *not* on Hugging Face has to be baked into the image instead.

### Files

| File | Role |
|---|---|
| `handler.py` | Loads the model at module scope, then answers one job per call |
| `model_cache.py` | Resolves the cached snapshot path. Dependency-free, so it is unit-testable without CUDA |
| `requirements.txt` | `runpod`, `transformers`, `accelerate` — **not** `torch` |
| `Dockerfile` | `pytorch/pytorch:2.15.0-cuda13.2-cudnn9-runtime` (2.9.1 on CUDA 12.8 until 2026-11-26) |
| `.runpod/hub.json` | Hub metadata, exposes `MODEL_ID` as a configurable env var |

> The SDK's handler contract — control keys, exceptions, streaming, concurrency — is documented in [sdk/worker.md](../../sdk/worker.md).

### Three things `handler.py` does deliberately

**1. Import order is load-bearing.**

```python
_CACHED_PATH = snapshot_path(MODEL_ID)     # before transformers
if _CACHED_PATH:
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer
```

`HF_HUB_OFFLINE` is read when `huggingface_hub` is imported. Set it afterwards and it silently does nothing — you would think you were serving from cache while actually downloading on the clock. Hence the dependency-free `model_cache` module: it can run before the heavy imports.

**2. The docs and the SDK disagree about where the cache lives.**

| Source | Path |
|---|---|
| Docs (`serverless/development/huggingface-models`) | `/runpod-volume/huggingface-cache/hub/models--<org>--<name>/snapshots/<rev>` |
| SDK (`runpod.serverless.utils.rp_model_cache`, unchanged through 1.12.0) | `/runpod/cache/<org>/<name>/<revision>` |

Which one an endpoint actually populates is undocumented, so `model_cache.py` probes both — two `stat()` calls at import, and no guess.

**Measured on 2026-10-11: the docs path.** The worker's `cache_probe` line showed `/runpod-volume/huggingface-cache/hub/models--Qwen--Qwen2.5-1.5B-Instruct/snapshots/989aa79…`, and `/runpod/cache` did not exist. `/runpod-volume` held nothing but `huggingface-cache`.

**3. It falls back to the Hub when there is no cache.**

`snapshot_path()` returns `None` rather than raising, so the same file runs locally (downloads from the Hub) and on Runpod (loads from cache). Runpod's own example raises here, which makes its handler impossible to test off-platform.

The response reports which path was taken:

```json
{ "loaded_from": "cache", "cache_path": "<the snapshot directory>", "model_load_seconds": <s>, "device": "cuda:0" }
```

At import the worker also logs one `cache_probe` line: a JSON object with both candidate roots, what each contains (directory names only) and the path it resolved. One cold start's log answers which layout the platform populated.

### Step 1 — Deploy from GitHub

Nothing to build locally. Runpod clones the repo, builds the image and stores it in its own registry.

1. Console → [Settings](https://console.runpod.io/user/settings) → **Connections** → **GitHub** → **Connect**.
2. [Serverless](https://console.runpod.io/serverless) → **New Endpoint** → **Import Git Repository** → `notes-on-runpod`.
3. **Branch** `main`, **Dockerfile Path** `/serverless/02-llm-chat/Dockerfile`, **Advanced settings → Build context** `/serverless/02-llm-chat`. The build context is required and confirmed working — without it the build fails with `"/handler.py": not found`. Save it before triggering a build.
4. In **Endpoint Configuration**, set **Model** to `Qwen/Qwen2.5-1.5B-Instruct`. The console shows the model size and the GPU it suggests. It stores the value as the environment variable `MODEL_NAME`; `handler.py` reads `MODEL_ID` first, then `MODEL_NAME`.
5. **Active Workers 0**, **Max Workers** 1–2, GPU per the console's suggestion (16GB is ample for 1.5B).
6. Set the CUDA version to **13.2** or newer. The image's torch is a CUDA 13.2 build, and older drivers cannot run it. (CUDA 12.8 until 2026-11-26.)
7. **Deploy Endpoint**, then watch the **Builds** tab.

> **"runpod.serverless.start() handler not found in your repo"** may appear before you deploy. The console looks for the handler through GitHub's code search, and this repository is not in that index. The warning was harmless here: the build succeeded and the handler served requests.

> The first build pulls a ~4GB base image, so expect several minutes. Later builds reuse cached layers.

> **Every push redeploys.** The docs say a **GitHub release** is required, but every push to the connected branch triggered a build: this endpoint had 24 releases by 2026-11-07, one per merge to `main`, including merges that changed nothing under `serverless/02-llm-chat/`. Get the config right before deploying — each loop is a full image build.
>
> **A repository rename keeps the connection** ([#210](https://github.com/litkhai/notes-on-runpod/issues/210)): after the rename to `notes-on-runpod` on 2026-12-14 the next merges built and rolled out as before, with image names under the new name; the console's **GitHub repository** field still shows `litkhai/runpod-hols` (GitHub redirects it).

### Step 2 — Call it

```bash
source ../../.env
curl -X POST "https://api.runpod.ai/v2/$RUNPOD_ENDPOINT_ID/runsync" \
  -H "Authorization: Bearer $RUNPOD_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"input": {"prompt": "What is Runpod Serverless in two sentences?", "max_tokens": 120}}'
```

Message form works too:

```json
{"input": {"messages": [
  {"role": "system", "content": "Answer with a single word."},
  {"role": "user", "content": "What colour is the sky on a clear day?"}
]}}
```

| Field | Default | Notes |
|---|---|---|
| `prompt` | — | Either this or `messages` |
| `messages` | — | `[{role, content}, …]` |
| `system` | "You are a concise, helpful assistant." | Ignored when `messages` is given |
| `max_tokens` | 256 | Clamped to 1024 |
| `temperature` | 0.7 | `0` disables sampling |
| `top_p` | 0.9 | Not passed when `temperature` is `0` |

### Step 3 — Watch the cold start

Send one request, wait for the worker to idle out, then send another. The first pays container start plus `model_load_seconds`; the second pays neither. That gap is exactly what module-scope loading buys, and why `workers_min = 0` trades latency for cost.

Measured on 2026-10-11 (RTX A5000, CA-MTL-1, idle timeout 5 s, FlashBoot off):

| Request | `delayTime` | `executionTime` |
|---|---|---|
| First prompt | 12,142 ms | 1,259 ms |
| Same prompt again | 126 ms | 846 ms |
| `messages` form | 133 ms | 305 ms |
| No prompt (fails by design) | 127 ms | 129 ms |

Re-run 2026-11-25 on SDK 2.4.0, after the console rebuilt the endpoint from `main` (RTX A5000, CA-MTL-1, same settings):

| Request | `delayTime` | `executionTime` |
|---|---|---|
| First prompt | 17,864 ms | 1,789 ms |
| Same prompt again | 137 ms | 860 ms |
| `messages` form | 164 ms | 112 ms |
| No prompt (fails by design) | 134 ms | 52 ms |

All four behaved as before: `loaded_from: cache`, `blue` for the `messages` form, and `FAILED` with the handler's message for no prompt. `model_load_seconds` was 3.42 (2.37 on 1.12.0). The first request was slower, but one cold sample on a freshly rebuilt endpoint does not separate the SDK from the host; warm requests matched.

Re-run 2026-11-26 on PyTorch 2.15 / CUDA 13.2, `transformers` 5.24.1, `accelerate` 1.16.0 ([#143](https://github.com/litkhai/notes-on-runpod/issues/143)). The image was built locally and run on a temporary REST v2 endpoint (pools `AMPERE_16`, `AMPERE_24`, `ADA_24`, `allowedCudaVersions: ["13.2"]`, FlashBoot off), which has no Model field, so the model came from the Hub:

| Request | `delayTime` | `executionTime` |
|---|---|---|
| First prompt | 200,190 ms | 2,047 ms |
| Same prompt again | 103 ms | 955 ms |
| `messages` form | 95 ms | 212 ms |
| No prompt (fails by design) | 97 ms | 239 ms |

RTX A4500 in EU-RO-1, `loaded_from: hub`, `model_load_seconds` 39.53. The first request's 200 s is an image pull on a host that had never seen it plus the Hub download; it is not comparable with the console endpoint's cached-model figures above. The PyTorch 2.15 images use the system Python, marked externally managed (PEP 668), so the Dockerfile sets `PIP_BREAK_SYSTEM_PACKAGES=1`.

On the console endpoint, 2026-11-26: the endpoint's minimum CUDA version was changed from 12.8 to 13.2 over REST v2 (`PATCH /v2/serverless/{id}` with `{"gpu": {"minCudaVersion": "13.2"}}`, nothing else changed), then the merge rebuilt the image from `main`. **Old workers kept serving for about 30 minutes after the build:** workers marked `isStale` on the previous image (PyTorch 2.9.1) took the first requests, so they were discarded; the new image's workers had all come up 30 minutes later. On the new image (RTX A5000, CA-MTL-1, `loaded_from: cache`):

| Request | `delayTime` | `executionTime` |
|---|---|---|
| First prompt | 14,596 ms | 1,388 ms |
| Same prompt again | not served — queued 234 s and 833 s with workers reported idle, cancelled | |
| `messages` form | 13,775 ms (`Blue.`) | 738 ms |
| No prompt (fails by design) | 12,314 ms | 82 ms |

Check `isStale` in `GET /v2/serverless/{id}/workers` before trusting a result right after a rebuild.

**One worker took every job, 2026-11-26** ([#147](https://github.com/litkhai/notes-on-runpod/issues/147)). Six sequential requests, about 2 s apart once each finished, all completed and all ran on the same worker. Two started within 0.15 s; four waited 22 s (the first, a cold start), 32, 30 and 66 s, and while they waited `/health` showed one idle, ready worker that did not take them. With `idleTimeout` 5 s the serving worker's container appears to be stopping and starting between jobs, and the queue waits for it rather than for the idle one. The 234 s and 833 s waits above came during the rollout, when workers were churning; they did not recur at that length.

**Re-run with the workers list sampled every 2 s, 2026-12-07** ([#176](https://github.com/litkhai/notes-on-runpod/issues/176)). The endpoint read back FlashBoot `OFF`, `idleTimeout` 5 s, `workers.max` 2, RTX A5000 in CA-MTL-1. Six sequential requests again. Three started in about 0.14 s, on the worker that had just finished the previous job. Three waited 14.7, 19.2 and 31.1 s, and each went to a different worker, which the list showed as `IDLE` until about 4 s into the wait and then `RUNNING` until the job started. All the while `/health` reported `idle` 1–2, and the list held five workers marked `IDLE`, more than `workers.max`. So `IDLE` in the list and `idle` in `/health` do not mean a warm container: a job sent to such a worker waits for its container to start and load the model — a cold start, with FlashBoot off. This replaces the reading above that the queue waits for one worker; the waiting jobs went to three different workers. Execution took 0.13–1.8 s. FlashBoot on and a longer `idleTimeout` were not tried.

The worker had pulled the image and the model before the first request — that happens right after a build, and the pull took about 3 minutes. The 12 s is container start, imports, `model_load_seconds` of 2.37 and the SDK's fitness checks (0.46 s). A host that has never seen the image adds the pull.

### Local testing

Possible but slow: on CPU a 1.5B model generates at a few tokens per second, and the first run downloads roughly 3GB.

```bash
uv venv --python 3.11 .venv
uv pip install --python .venv/bin/python torch transformers accelerate runpod
.venv/bin/python handler.py
```

The cache resolver is testable on its own with no dependencies at all:

```bash
python3 -c "from model_cache import snapshot_path; print(snapshot_path('Qwen/Qwen2.5-1.5B-Instruct'))"
# None locally — meaning the handler would fall back to the Hub
```

### Troubleshooting

| Symptom | Cause |
|---|---|
| `"/handler.py": not found` during build | **Build context** not set, or saved after the build was triggered. Put `/serverless/02-llm-chat` in Advanced settings and save before triggering |
| `loaded_from: "hub"` on Runpod | The endpoint's **Model** field is empty or does not match `MODEL_ID` |
| Very long first request | Model was downloaded, not cached — check the Model field |
| CUDA OOM | GPU too small; raise it or pick a smaller model |
| Changes not live | You pushed but did not create a **GitHub release** |
| `no kernel image is available for execution on the device`, then `Worker is unhealthy, exiting.` | The worker's GPU is newer than the image's torch build. The 16/24 GB pools include RTX PRO 6000 Blackwell MIG slices (sm_120); a CUDA 12.6 torch stops at sm_90. Use the CUDA 12.8 image |
| `runpod.serverless.start() handler not found in your repo` | Console warning from GitHub code search; harmless when the repository is not indexed |
| `curl` on the worker logs URL never returns | `/v2/serverless/{endpoint}/workers/{worker}/logs` is a stream that does not close. Use `curl -m 20` and read what arrived |

### What was run

Verified on Runpod Serverless, 2026-10-11: SDK 1.12.0, image `pytorch/pytorch:2.9.1-cuda12.8-cudnn9-runtime` built by the console from this lab, RTX A5000. Build, deploy, all four requests above, and the cache path.
Build, deploy, all four requests above, and the cache path.

Re-run 2026-11-25 on SDK 2.4.0 (`runpod~=2.4.0`): the console rebuilt the endpoint from `main` after [#139](https://github.com/litkhai/notes-on-runpod/pull/139), and the same four requests completed or failed as on 1.12.0, on RTX A5000.

Also verified 2026-10-11 on `NVIDIA RTX PRO 6000 Blackwell Server Edition MIG 1g.24gb` (sm_120), same image, with the endpoint's GPU list narrowed to that type for one request: the container logged `cache_probe` with the docs layout populated, loaded the model from cache in 1.49 s on `cuda:0`, and the SDK fitness checks started (`GPU binary test passed: 1 GPU(s) healthy (CUDA 13.0)`, memory check passed; the rest of the log was not captured). The request completed with `loaded_from: cache`. The REST API does not accept that MIG type in `gpuTypeIds`; the GraphQL `saveEndpoint` mutation with `gpuIds: "AMPERE_24,-NVIDIA RTX A5000,-NVIDIA L4,-NVIDIA GeForce RTX 3090"` selected it.

The current handler (sampling arguments passed only when `temperature` > 0) was rebuilt by the console from `main` and run 2026-10-11 on `NVIDIA RTX PRO 6000 Blackwell Server Edition MIG 1g.24gb` with the endpoint's original GPU list: one `temperature: 0` request completed with `loaded_from: cache`, all seven SDK fitness checks passed, and the worker log between `Started.` and `Finished.` carried no `generation flags are not valid` warning. The previous handler logged that warning for `top_p` on every greedy request.

Not run: FlashBoot, and a cold start on a host without the image. The CUDA 12.6 image that preceded it built and served on an RTX A5000 but failed on Blackwell MIG workers, which is why the base changed.

---

## 한국어

**목표:** 소형 instruct 모델을 Serverless 로 서빙합니다. 배포는 GitHub 연동으로, 가중치는 컨테이너 이미지가 아니라 Runpod 의 모델 캐시에서 공급받습니다.

**소요 시간:** 약 30분 · **비용:** 요청이 실행되는 동안의 GPU 시간만

### 이 랩이 필요한 이유

Lab 01 은 배포 흐름을 가르쳤지만, hello-world 핸들러로는 Serverless 에서 정작 중요한 것을 보여줄 수 없습니다. **모델이 어디에 있고, 그것을 로드하는 비용을 누가 내는가** 입니다. 이 랩이 그것을 드러냅니다.

| | Lab 01 | Lab 02 |
|---|---|---|
| 이미지 | `python:3.11-slim`, 106MB | PyTorch CUDA runtime, 약 4GB |
| 모델 | 없음 | `Qwen/Qwen2.5-1.5B-Instruct`, 이미지에 없음 |
| 배포 | Docker Hub 또는 GitHub | GitHub |
| 다루는 것 | handler, job, 엔드포인트 | 모델 캐싱, 콜드 스타트, 모듈 스코프 로딩 |

### 핵심 — 모델이 있을 수 있는 곳

| 위치 | 콜드 스타트 | 이미지 크기 | 다운로드 과금 |
|---|---|---|---|
| 런타임 다운로드 | 느림, 새 워커마다 | 작음 | **있음** — 받는 동안 과금 |
| 이미지에 굽기 | 빠름 | 매우 큼 | 없음, 대신 빌드·pull 이 느림 |
| **Runpod 모델 캐시** | 수 초 | 작음 | **없음** |
| **`VolumeCache`** (SDK 1.12+) | 첫 회 이후 수 초 | 작음 | 없음 — 대신 네트워크 볼륨 비용 |

Runpod 문서에 명시돼 있습니다. *"You aren't billed for worker time while your model is being downloaded."* 같은 호스트의 워커들은 사본 하나를 공유합니다. 이 저장소가 **코드는 Git 에, 가중치는 Model 필드에** 두는 이유입니다. 둘은 양자택일이 아니라 함께 씁니다.

모델 캐싱은 public, gated(Hugging Face 토큰 필요), 그리고 Hugging Face 에 있는 private 모델까지 지원합니다. Hugging Face 에 *없는* private 모델이라면 이미지에 구워야 합니다.

### 파일 구성

| 파일 | 역할 |
|---|---|
| `handler.py` | 모듈 스코프에서 모델을 로드하고, 호출마다 작업 1건을 처리 |
| `model_cache.py` | 캐시된 스냅샷 경로 확인. 의존성이 없어 CUDA 없이도 단위 테스트 가능 |
| `requirements.txt` | `runpod`, `transformers`, `accelerate` — `torch` 는 **없음** |
| `Dockerfile` | `pytorch/pytorch:2.15.0-cuda13.2-cudnn9-runtime` (2026-11-26 전까지 CUDA 12.8 의 2.9.1) |
| `.runpod/hub.json` | Hub 메타데이터, `MODEL_ID` 를 설정 가능한 환경변수로 노출 |

> SDK 의 핸들러 계약(제어 키, 예외 처리, 스트리밍, 동시성)은 [sdk/worker.md](../../sdk/worker.md) 에 정리돼 있습니다.

### `handler.py` 가 의도적으로 하는 세 가지

**1. import 순서가 동작에 영향을 줍니다.**

```python
_CACHED_PATH = snapshot_path(MODEL_ID)     # transformers 보다 먼저
if _CACHED_PATH:
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer
```

`HF_HUB_OFFLINE` 는 `huggingface_hub` 가 import 될 때 읽힙니다. 그 뒤에 설정하면 아무 효과 없이 조용히 무시되고, 캐시에서 서빙한다고 믿는 동안 실제로는 과금되며 다운로드하게 됩니다. 무거운 import 앞에서 실행될 수 있도록 `model_cache` 모듈을 의존성 없이 분리한 이유입니다.

**2. 문서와 SDK 가 캐시 위치를 다르게 말합니다.**

| 출처 | 경로 |
|---|---|
| 문서 (`serverless/development/huggingface-models`) | `/runpod-volume/huggingface-cache/hub/models--<org>--<name>/snapshots/<rev>` |
| SDK (`runpod.serverless.utils.rp_model_cache`, unchanged through 1.12.0) | `/runpod/cache/<org>/<name>/<revision>` |

엔드포인트가 실제로 어느 쪽을 채우는지는 문서화돼 있지 않습니다. 그래서 `model_cache.py` 가 양쪽을 모두 확인합니다. import 시점의 `stat()` 두 번이면 되므로 추측할 이유가 없습니다.

**2026-10-11 측정 결과: 문서 쪽 경로입니다.** 워커의 `cache_probe` 줄에 `/runpod-volume/huggingface-cache/hub/models--Qwen--Qwen2.5-1.5B-Instruct/snapshots/989aa79…` 가 찍혔고, `/runpod/cache` 는 존재하지 않았습니다. `/runpod-volume` 에는 `huggingface-cache` 하나만 있었습니다.

**3. 캐시가 없으면 Hub 로 폴백합니다.**

`snapshot_path()` 는 예외를 던지지 않고 `None` 을 반환합니다. 덕분에 같은 파일이 로컬(Hub 다운로드)과 Runpod(캐시 로드) 양쪽에서 동작합니다. Runpod 공식 예제는 여기서 예외를 던지기 때문에 플랫폼 밖에서는 테스트할 수 없습니다.

응답이 어느 경로를 탔는지 알려줍니다.

```json
{ "loaded_from": "cache", "cache_path": "<스냅샷 디렉토리>", "model_load_seconds": <초>, "device": "cuda:0" }
```

워커는 import 시점에 `cache_probe` 로 시작하는 로그 한 줄도 남깁니다. 두 후보 루트, 각각에 무엇이 있는지(디렉토리 이름만), 실제로 고른 경로를 담은 JSON 객체입니다. 콜드 스타트 한 번의 로그로 플랫폼이 어느 구조를 채웠는지 알 수 있습니다.

### 1단계 — GitHub 연동 배포

로컬에서 빌드할 것이 없습니다. Runpod 이 저장소를 클론해 이미지를 빌드하고 자체 레지스트리에 저장합니다.

1. 콘솔 → [Settings](https://console.runpod.io/user/settings) → **Connections** → **GitHub** → **Connect**.
2. [Serverless](https://console.runpod.io/serverless) → **New Endpoint** → **Import Git Repository** → `notes-on-runpod`.
3. **Branch** `main`, **Dockerfile Path** `/serverless/02-llm-chat/Dockerfile`, **Advanced settings → Build context** `/serverless/02-llm-chat`. Build context 는 필수이며 동작이 확인됐습니다. 지정하지 않으면 `"/handler.py": not found` 로 실패합니다. 빌드 트리거 전에 저장하세요.
4. **Endpoint Configuration** 에서 **Model** 에 `Qwen/Qwen2.5-1.5B-Instruct` 입력. 콘솔이 모델 크기와 권장 GPU 를 표시합니다. 이 값은 환경변수 `MODEL_NAME` 으로 저장됩니다. `handler.py` 는 `MODEL_ID` 를 먼저 읽고, 없으면 `MODEL_NAME` 을 읽습니다.
5. **Active Workers 0**, **Max Workers** 1~2, GPU 는 콘솔 권장값 (1.5B 에는 16GB 로 충분).
6. CUDA 버전을 **13.2** 이상으로 지정. 이미지의 torch 가 CUDA 13.2 빌드라 더 오래된 드라이버에서는 실행되지 않습니다. (2026-11-26 전까지는 CUDA 12.8.)
7. **Deploy Endpoint** 후 **Builds** 탭에서 진행 확인.

> 배포 전에 **"runpod.serverless.start() handler not found in your repo"** 경고가 뜰 수 있습니다. 콘솔은 GitHub 코드 검색으로 핸들러를 찾는데, 이 저장소는 그 색인에 없습니다. 이 실습에서는 무해했습니다. 빌드는 성공했고 핸들러는 요청을 처리했습니다.

> 첫 빌드는 약 4GB 베이스 이미지를 받으므로 수 분 걸립니다. 이후 빌드는 레이어 캐시를 재사용합니다.

> **푸시할 때마다 재배포됩니다.** 문서는 **GitHub 릴리스**가 필요하다고 하지만, 연결된 브랜치에 푸시할 때마다 빌드가 돌았습니다. 이 엔드포인트는 2026-11-07 까지 `main` 머지마다 하나씩 릴리스 24개가 쌓였고, `serverless/02-llm-chat/` 아래를 전혀 바꾸지 않은 머지도 포함됩니다. 매번 이미지 전체를 빌드하므로 배포 전에 설정을 제대로 잡아두세요.
>
> **저장소 이름을 바꿔도 연결은 유지됩니다** ([#210](https://github.com/litkhai/notes-on-runpod/issues/210)): 2026-12-14 에 `notes-on-runpod` 로 바꾼 뒤에도 다음 머지들이 이전처럼 빌드·배포됐고 이미지 이름은 새 이름으로 바뀌었습니다. 콘솔의 **GitHub repository** 필드는 여전히 `litkhai/runpod-hols` 입니다 (GitHub 가 넘겨줌).

### 2단계 — 호출

```bash
source ../../.env
curl -X POST "https://api.runpod.ai/v2/$RUNPOD_ENDPOINT_ID/runsync" \
  -H "Authorization: Bearer $RUNPOD_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"input": {"prompt": "Runpod Serverless 를 두 문장으로 설명해줘", "max_tokens": 120}}'
```

메시지 형식도 됩니다.

```json
{"input": {"messages": [
  {"role": "system", "content": "한 단어로만 답하세요."},
  {"role": "user", "content": "맑은 날 하늘은 무슨 색인가요?"}
]}}
```

| 필드 | 기본값 | 비고 |
|---|---|---|
| `prompt` | — | `messages` 와 둘 중 하나 |
| `messages` | — | `[{role, content}, …]` |
| `system` | "You are a concise, helpful assistant." | `messages` 를 주면 무시됨 |
| `max_tokens` | 256 | 1024 로 상한 |
| `temperature` | 0.7 | `0` 이면 샘플링 비활성화 |
| `top_p` | 0.9 | `temperature` 가 `0` 이면 넘기지 않음 |

### 3단계 — 콜드 스타트 관찰

요청을 한 번 보내고, 워커가 유휴 종료될 때까지 기다렸다가 다시 보내보세요. 첫 요청은 컨테이너 기동과 `model_load_seconds` 를 모두 부담하고, 두 번째는 둘 다 부담하지 않습니다. 이 차이가 모듈 스코프 로딩이 만들어내는 이득이며, `workers_min = 0` 이 지연시간과 비용을 맞바꾸는 지점입니다.

2026-10-11 측정값 (RTX A5000, CA-MTL-1, 유휴 타임아웃 5초, FlashBoot 꺼짐):

| 요청 | `delayTime` | `executionTime` |
|---|---|---|
| 첫 프롬프트 | 12,142 ms | 1,259 ms |
| 같은 프롬프트 다시 | 126 ms | 846 ms |
| `messages` 형식 | 133 ms | 305 ms |
| 프롬프트 없음 (의도된 실패) | 127 ms | 129 ms |

2026-11-25 SDK 2.4.0으로 다시 측정했습니다. 콘솔이 `main`에서 엔드포인트를 다시 빌드한 뒤입니다(RTX A5000, CA-MTL-1, 설정 동일).

| 요청 | `delayTime` | `executionTime` |
|---|---|---|
| 첫 프롬프트 | 17,864 ms | 1,789 ms |
| 같은 프롬프트 다시 | 137 ms | 860 ms |
| `messages` 형식 | 164 ms | 112 ms |
| 프롬프트 없음 (의도된 실패) | 134 ms | 52 ms |

네 요청 모두 전과 같이 동작했습니다. `loaded_from: cache`였고, `messages` 형식은 `blue`를 답했고, 프롬프트 없는 요청은 핸들러의 메시지와 함께 `FAILED`였습니다. `model_load_seconds`는 3.42초였습니다(1.12.0에서는 2.37초). 첫 요청은 더 느렸지만, 새로 빌드한 엔드포인트에서 콜드 한 번만 잰 값이라 SDK 탓인지 호스트 탓인지 가를 수 없습니다. 웜 요청은 비슷했습니다.

2026-11-26 PyTorch 2.15 / CUDA 13.2, `transformers` 5.24.1, `accelerate` 1.16.0 으로 다시 실행했습니다 ([#143](https://github.com/litkhai/notes-on-runpod/issues/143)). 이미지를 로컬에서 빌드해 임시 REST v2 엔드포인트(풀 `AMPERE_16`, `AMPERE_24`, `ADA_24`, `allowedCudaVersions: ["13.2"]`, FlashBoot 꺼짐)에서 돌렸습니다. REST 에는 Model 필드가 없어 모델은 Hub 에서 받았습니다.

| 요청 | `delayTime` | `executionTime` |
|---|---|---|
| 첫 프롬프트 | 200,190 ms | 2,047 ms |
| 같은 프롬프트 다시 | 103 ms | 955 ms |
| `messages` 형식 | 95 ms | 212 ms |
| 프롬프트 없음 (의도된 실패) | 97 ms | 239 ms |

EU-RO-1 의 RTX A4500, `loaded_from: hub`, `model_load_seconds` 39.53. 첫 요청의 200초는 이미지를 처음 받는 호스트의 이미지 풀과 Hub 다운로드를 합친 값이라, 위의 콘솔 엔드포인트(캐시된 모델) 수치와 비교할 수 없습니다. PyTorch 2.15 이미지는 외부 관리 환경(PEP 668)으로 표시된 시스템 Python 을 써서, Dockerfile 에 `PIP_BREAK_SYSTEM_PACKAGES=1` 을 넣었습니다.

2026-11-26 콘솔 엔드포인트: 최소 CUDA 버전을 REST v2 로 12.8 에서 13.2 로 바꾸고 (`PATCH /v2/serverless/{id}` 에 `{"gpu": {"minCudaVersion": "13.2"}}`, 다른 설정은 그대로), 병합으로 `main` 에서 이미지를 다시 빌드했습니다. **빌드 뒤 약 30분 동안 이전 워커가 계속 요청을 받았습니다.** 이전 이미지(PyTorch 2.9.1)에 `isStale` 로 표시된 워커가 첫 요청들을 처리해서 그 결과는 버렸고, 30분 뒤에야 새 이미지 워커로 모두 바뀌었습니다. 새 이미지 결과 (RTX A5000, CA-MTL-1, `loaded_from: cache`):

| 요청 | `delayTime` | `executionTime` |
|---|---|---|
| 첫 프롬프트 | 14,596 ms | 1,388 ms |
| 같은 프롬프트 다시 | 처리 안 됨 — 워커가 idle 로 보이는데 큐에서 234초, 833초 대기 후 취소 | |
| `messages` 형식 | 13,775 ms (`Blue.`) | 738 ms |
| 프롬프트 없음 (의도된 실패) | 12,314 ms | 82 ms |

다시 빌드한 직후의 결과는 `GET /v2/serverless/{id}/workers` 의 `isStale` 을 확인한 뒤에 믿을 것.

**모든 작업을 워커 하나가 받았다, 2026-11-26** ([#147](https://github.com/litkhai/notes-on-runpod/issues/147)). 앞 요청이 끝난 뒤 약 2초 간격으로 요청 6건을 차례로 보냈더니 모두 완료됐고 모두 같은 워커에서 돌았다. 2건은 0.15초 안에 시작했고 4건은 22초(첫 요청, 콜드 스타트), 32, 30, 66초를 기다렸다. 기다리는 동안 `/health` 에는 작업을 받지 않는 idle, ready 워커가 하나 보였다. `idleTimeout` 5초에서는 처리하던 워커의 컨테이너가 작업 사이에 멈췄다 다시 뜨는 것으로 보이고, 큐는 idle 워커가 아니라 그 워커를 기다린다. 위의 234초, 833초 대기는 워커가 계속 바뀌던 교체 중에 생겼고, 그 길이로는 다시 나타나지 않았다.

**워커 목록을 2초마다 찍으며 다시 실행, 2026-12-07** ([#176](https://github.com/litkhai/notes-on-runpod/issues/176)). 엔드포인트 설정은 FlashBoot `OFF`, `idleTimeout` 5초, `workers.max` 2, CA-MTL-1 의 RTX A5000 이었다. 다시 요청 6건을 차례로 보냈다. 3건은 약 0.14초 만에, 직전 작업을 막 끝낸 워커에서 시작했다. 3건은 14.7, 19.2, 31.1초를 기다렸고 각각 다른 워커로 갔다. 그 워커는 대기 시작 후 약 4초까지 목록에 `IDLE` 로, 그 뒤 작업이 시작될 때까지 `RUNNING` 으로 보였다. 그동안 `/health` 는 계속 `idle` 1–2 였고, 목록에는 `workers.max` 보다 많은 5개 워커가 `IDLE` 로 있었다. 즉 목록의 `IDLE` 과 `/health` 의 `idle` 은 따뜻한 컨테이너를 뜻하지 않는다. 그런 워커로 간 작업은 컨테이너가 뜨고 모델을 올릴 때까지 기다린다 — FlashBoot 를 끈 콜드 스타트다. 위에서 큐가 워커 하나를 기다린다고 본 해석은 이것으로 바로잡는다. 기다린 작업은 서로 다른 워커 3개로 갔다. 실행 시간은 0.13–1.8초. FlashBoot 켜기와 더 긴 `idleTimeout` 은 시도하지 않았다.

첫 요청 전에 워커가 이미지와 모델을 미리 받아 두었습니다. 빌드 직후에 일어나며, 이미지 받는 데 약 3분이 걸렸습니다. 12초는 컨테이너 시작, import, `model_load_seconds` 2.37초, SDK 시작 점검 0.46초를 합친 값입니다. 이미지를 처음 받는 호스트라면 그 시간이 더해집니다.

### 로컬 테스트

가능하지만 느립니다. CPU 에서 1.5B 모델은 초당 몇 토큰 수준이고, 첫 실행에서 약 3GB 를 받습니다.

```bash
uv venv --python 3.11 .venv
uv pip install --python .venv/bin/python torch transformers accelerate runpod
.venv/bin/python handler.py
```

캐시 확인 로직은 의존성 없이 단독으로 테스트할 수 있습니다.

```bash
python3 -c "from model_cache import snapshot_path; print(snapshot_path('Qwen/Qwen2.5-1.5B-Instruct'))"
# 로컬에서는 None — 핸들러가 Hub 로 폴백한다는 뜻
```

### 문제 해결

| 증상 | 원인 |
|---|---|
| 빌드 중 `"/handler.py": not found` | **Build context** 미지정이거나, 빌드 트리거 후에 저장한 경우. Advanced settings 에 `/serverless/02-llm-chat` 를 넣고 저장한 뒤 트리거할 것 |
| Runpod 에서 `loaded_from: "hub"` | 엔드포인트 **Model** 필드가 비었거나 `MODEL_ID` 와 불일치 |
| 첫 요청이 지나치게 오래 걸림 | 캐시가 아니라 다운로드한 것. Model 필드 확인 |
| CUDA OOM | GPU 가 작음. 사양을 올리거나 더 작은 모델 사용 |
| 변경사항이 반영되지 않음 | 푸시만 하고 **GitHub 릴리스**를 만들지 않음 |
| `no kernel image is available for execution on the device` 후 `Worker is unhealthy, exiting.` | 워커의 GPU 가 이미지의 torch 빌드보다 새것. 16/24 GB 풀에는 RTX PRO 6000 Blackwell MIG 조각(sm_120)이 섞여 있고, CUDA 12.6 torch 는 sm_90 까지만 지원한다. CUDA 12.8 이미지를 쓸 것 |
| `runpod.serverless.start() handler not found in your repo` | GitHub 코드 검색에 기댄 콘솔 경고. 저장소가 색인에 없으면 무해하다 |
| 워커 로그 URL 에 대한 `curl` 이 끝나지 않음 | `/v2/serverless/{endpoint}/workers/{worker}/logs` 는 닫히지 않는 스트림이다. `curl -m 20` 으로 받고 그때까지 온 내용을 읽을 것 |

### 실행한 것

2026-10-11 Runpod Serverless 에서 검증: SDK 1.12.0, 이 실습으로 콘솔이 빌드한 `pytorch/pytorch:2.9.1-cuda12.8-cudnn9-runtime` 기반 이미지, RTX A5000. 빌드, 배포, 위 요청 네 건, 캐시 경로.
빌드, 배포, 위 요청 네 건, 캐시 경로.

2026-11-25 SDK 2.4.0(`runpod~=2.4.0`)으로 다시 실행: [#139](https://github.com/litkhai/notes-on-runpod/pull/139) 병합 뒤 콘솔이 `main`에서 엔드포인트를 다시 빌드했고, 같은 요청 네 건이 RTX A5000에서 1.12.0 때와 같이 완료되거나 실패했다.

2026-10-11 `NVIDIA RTX PRO 6000 Blackwell Server Edition MIG 1g.24gb` (sm_120) 에서도 같은 이미지로 검증: 요청 한 건 동안 엔드포인트 GPU 목록을 이 타입으로 좁혔다. 컨테이너가 docs 레이아웃이 채워진 `cache_probe` 를 남기고, 캐시에서 1.49 초 만에 `cuda:0` 에 모델을 올렸고, SDK fitness check 가 시작됐다 (`GPU binary test passed: 1 GPU(s) healthy (CUDA 13.0)`, 메모리 체크 통과; 그 뒤 로그는 수집하지 못함). 요청은 `loaded_from: cache` 로 완료됐다. REST API 는 이 MIG 타입을 `gpuTypeIds` 로 받지 않으며, GraphQL `saveEndpoint` 뮤테이션에 `gpuIds: "AMPERE_24,-NVIDIA RTX A5000,-NVIDIA L4,-NVIDIA GeForce RTX 3090"` 를 주어 선택했다.

현재 핸들러(`temperature` > 0 일 때만 샘플링 인자를 넘김)는 콘솔이 `main` 에서 다시 빌드했고, 2026-10-11 엔드포인트의 원래 GPU 목록으로 `NVIDIA RTX PRO 6000 Blackwell Server Edition MIG 1g.24gb` 에서 실행했다: `temperature: 0` 요청 한 건이 `loaded_from: cache` 로 완료됐고, SDK fitness check 일곱 개가 모두 통과했으며, 워커 로그의 `Started.` 와 `Finished.` 사이에 `generation flags are not valid` 경고가 없었다. 이전 핸들러는 greedy 요청마다 `top_p` 에 대해 이 경고를 남겼다.

실행하지 않은 것: FlashBoot, 이미지가 없는 호스트의 콜드 스타트. 그 전의 CUDA 12.6 이미지는 RTX A5000 에서 빌드되고 요청을 처리했지만 Blackwell MIG 워커에서 실패했고, 그래서 베이스를 바꿨습니다.
