# Pod Track

[English](#english) | [한국어](#한국어)

> **Status:** Lab 01 has working scripts, verified read-only against a real account. An actual Pod launch has not been run — it bills.
> **상태:** Lab 01 은 스크립트가 동작하며 실제 계정에 읽기 전용으로 검증했습니다. 실제 Pod 기동은 과금되므로 아직 실행하지 않았습니다.

---

## English

A Pod is a **GPU or CPU container you rent and control**. Unlike Serverless, it stays up until you stop it, keeps its filesystem, and you get shell access. This is where development, experimentation, and fine-tuning happen.

### 📚 Labs

| Lab | Status |
|---|---|
| [01-launch-connect](./01-launch-connect) | ✅ Run 2026-11-05 — launch from Python, connect over SSH, tear down. CPU by default |
| [02-storage](./02-storage) | ✅ Run 2026-11-05 — what survives a stop, a terminate, and a CPU Pod |
| [03-custom-template](./03-custom-template) | ✅ Run 2026-11-05 — a template with plain and secret environment variables |
| [04-pod-to-serverless](./04-pod-to-serverless) | ✅ Run 2026-11-05 — develop on a Pod, serve the same file from Serverless via a network volume |

### Core Concepts

**Storage — the concept that matters most.** Three tiers, and confusing them is how people lose work:

| Type | Lifetime | Mount | Use for |
|---|---|---|---|
| Container Disk | Destroyed on stop/terminate | `/` | OS, temp files |
| Volume Disk | Survives stop, dies on terminate | `/workspace` | Working code, datasets |
| Network Volume | Independent of any Pod, shareable | configurable | Model weights reused across Pods |

Anything you want to keep goes in `/workspace` or a Network Volume. Never leave work on the container disk.

**Choosing a data center for a Network Volume matters more than it looks.** The docs put it plainly: location "does not affect pricing, but the datacenter location will determine which GPU types your network volume can be used with." Pick a thinly-provisioned one and you quietly narrow your GPU options later.

Queried from the live API (`runpod_data_centers`, read-only, costs nothing):

| | Count |
|---|---|
| Data centers total | 49 |
| Reporting `global_network = true` | 20 |
| Supporting the S3-compatible API | 5 — `EUR-IS-1`, `EU-RO-1`, `EU-CZ-1`, `US-KS-2`, `US-CA-2` |

`EU-RO-1` is the default in [`terraform/02-pod`](../terraform/02-pod): it is in both sets and reported `storageSupport = true` on 2026-10-16, when a network volume was created there. `US-KS-2`, the previous default, is in both sets too but reported `storageSupport = false` that day, so a volume could not be created there.

**Access** — SSH, JupyterLab, VS Code / Cursor via Remote-SSH, or a web proxy for services you expose.

**Billing** — per minute, for as long as the Pod is running, idle or not. Stopping releases the GPU but still bills volume storage. Terminating removes everything. This is the single biggest difference from Serverless and the easiest way to run up a bill by accident.

### 🔍 Reference Review

Pods need no code repository — you launch them from the console, CLI, or SDK — so unlike the Serverless track there is no template repo to fork. The references are documentation and images.

| Resource | Notes |
|---|---|
| [Pods overview](https://docs.runpod.io/pods/overview) | Product concepts |
| [Choose a Pod](https://docs.runpod.io/pods/choose-a-pod) | GPU selection guidance |
| [Connect to a Pod](https://docs.runpod.io/pods/connect-to-a-pod) | SSH / Jupyter / VS Code |
| [Storage types](https://docs.runpod.io/pods/storage/types) | The three-tier model above |
| [Network volumes](https://docs.runpod.io/pods/storage/create-network-volumes) | Shared persistent storage |
| [Templates](https://docs.runpod.io/pods/templates/overview) | Official and custom templates |
| [Pricing](https://docs.runpod.io/pods/pricing) | Per-minute rates, savings plans |
| [runpod/containers](https://github.com/runpod/containers/tree/main/official-templates) | Dockerfiles behind official templates: `base`, `pytorch`, `nvidia-pytorch`, `rocm`, `pytorch-cluster` |
| [runpod/runpodctl](https://github.com/runpod/runpodctl) | CLI for launching and managing Pods |

Note that `runpod/containers` is shared ground with the Serverless track — `runpod/base` is both the Pod template base and the image the Serverless `worker-template` builds on.

### Queued Pods — wait for a GPU instead of failing

A REST v2 create with `queue` is placed when stock appears, instead of failing with *no instances currently available*. Run on 2026-11-24 with the lab key ([#111](https://github.com/litkhai/notes-on-runpod/issues/111)):

```bash
curl -X POST https://api.runpod.io/v2/pods -H "Authorization: Bearer $RUNPOD_API_KEY" \
  -H 'Content-Type: application/json' -d '{
  "name": "hol-q-now", "image": "runpod/base:1.0.2-ubuntu2404", "cloud": "SECURE",
  "gpu": {"id": "NVIDIA RTX 2000 Ada Generation", "count": 1}, "disk": 10,
  "queue": {"expiresAt": "2026-11-23T18:49:20Z", "allowedHours": {"monday": [9, 10, 11, 12]}}}'
```

| Step | What happened |
|---|---|
| Create, RTX 2000 Ada (Secure stock `NONE`) | `202` with a queued-pod object — `status: QUEUED`, `podId: null` — and `Location: /v2/queued-pods/{id}` |
| Create with `startsAt` two hours ahead | `202 QUEUED` at once, without trying to deploy |
| Create with `cpu` and `queue` | `400 queue is only supported for GPU pods` |
| While queued, 11 minutes | `spendRate.current` 0 in `GET /v2/account/limits`; no Pod in `/v2/pods` |
| Then | The scheduler placed it: `DEPLOYED`, `podId` set, `resolvedAt` 18:00:11 UTC. The Pod was `RUNNING` and `spendRate.current` read 0.241 — it bills from that moment. Deleted 14 s later |
| `DELETE /v2/queued-pods/{id}` | The future one became `CANCELLED`; the deployed one stayed `DEPLOYED`. Both 204, and a second DELETE is 204 too |

What it changes:

- **No retry loop for stock.** In October a type with no stock failed 10 creates out of 10 (C25), and stock flipped all day (C27). This RTX 2000 Ada read `NONE` before and after and was still placed in between. `queue` exists only on `POST /v2/pods`; the cluster lab's wait for A100 or H100 ([#93](https://github.com/litkhai/notes-on-runpod/issues/93)) still polls.
- **A queued Pod costs nothing until it deploys — then it bills without asking.** Bound it with `expiresAt` (default and cap 30 days) or `allowedHours`, and watch `/v2/queued-pods`. `notifyEmail` must be an address on the account; not tried here.
- **Billing lags.** Five minutes after the deploy, `/v2/billing/pods` had no record yet; `spendRate.current` is the live signal.

### ⚠️ Before You Start

Set a spending limit in the console, and get into the habit of terminating Pods the moment a lab ends. A forgotten Pod is the most common surprise on a Runpod bill.

---

## 한국어

Pod 는 **직접 빌려서 제어하는 GPU 또는 CPU 컨테이너**입니다. Serverless 와 달리 중지할 때까지 계속 떠 있고, 파일시스템이 유지되며, 셸 접속이 가능합니다. 개발, 실험, 파인튜닝이 이루어지는 곳입니다.

### 📚 실습 목록

| 실습 | 상태 |
|---|---|
| [01-launch-connect](./01-launch-connect) | ✅ 2026-11-05 실행 — Python 으로 기동, SSH 접속, 정리. 기본값 CPU |
| [02-storage](./02-storage) | ✅ 2026-11-05 실행 — 중지, 삭제, CPU Pod 에서 무엇이 남는가 |
| [03-custom-template](./03-custom-template) | ✅ 2026-11-05 실행 — 일반 환경변수와 시크릿 환경변수를 쓰는 템플릿 |
| [04-pod-to-serverless](./04-pod-to-serverless) | ✅ 2026-11-05 실행 — Pod 에서 개발하고, 네트워크 볼륨으로 같은 파일을 Serverless 에서 서빙 |

### 핵심 개념

**스토리지 — 가장 중요한 개념입니다.** 세 계층이 있고, 이걸 혼동하면 작업물을 잃습니다.

| 종류 | 수명 | 마운트 위치 | 용도 |
|---|---|---|---|
| Container Disk | 중지/삭제 시 소멸 | `/` | OS, 임시 파일 |
| Volume Disk | 중지해도 유지, 삭제 시 소멸 | `/workspace` | 작업 코드, 데이터셋 |
| Network Volume | Pod 와 독립적, 공유 가능 | 설정 가능 | 여러 Pod 에서 재사용하는 모델 가중치 |

보존해야 할 것은 반드시 `/workspace` 또는 Network Volume 에 둡니다. 컨테이너 디스크에 작업물을 남기지 마세요.

**Network Volume 의 데이터센터 선택은 보기보다 중요합니다.** 문서에 이렇게 적혀 있습니다. 위치가 "가격에 영향을 주지는 않지만, 볼륨을 어떤 GPU 타입과 함께 쓸 수 있는지를 결정한다." 물량이 적은 데이터센터를 고르면 나중에 GPU 선택지가 조용히 좁아집니다.

실제 API 조회 결과입니다 (`runpod_data_centers`, 읽기 전용, 비용 없음).

| | 개수 |
|---|---|
| 전체 데이터센터 | 49 |
| `global_network = true` | 20 |
| S3 호환 API 지원 | 5 — `EUR-IS-1`, `EU-RO-1`, `EU-CZ-1`, `US-KS-2`, `US-CA-2` |

[`terraform/02-pod`](../terraform/02-pod) 의 기본값은 `EU-RO-1` 입니다. 두 집합에 모두 속하고, 2026-10-16 네트워크 볼륨을 만들 때 `storageSupport = true` 였습니다. 이전 기본값 `US-KS-2` 도 두 집합에 속하지만 그날 `storageSupport = false` 여서 볼륨을 만들 수 없었습니다.

**접속** — SSH, JupyterLab, Remote-SSH 를 통한 VS Code / Cursor, 그리고 노출한 서비스용 웹 프록시.

**과금** — Pod 가 실행 중인 동안 유휴 여부와 무관하게 분 단위로 과금됩니다. Stop 하면 GPU 는 반납되지만 볼륨 스토리지 요금은 계속 나갑니다. Terminate 해야 전부 제거됩니다. Serverless 와의 가장 큰 차이이자, 실수로 비용이 늘어나는 가장 흔한 경로입니다.

### 🔍 참조 자료 검토

Pod 는 코드 저장소가 필요 없습니다. 콘솔, CLI, SDK 로 기동하기 때문에 Serverless 트랙처럼 포크할 템플릿 레포가 없습니다. 참조 대상은 문서와 이미지입니다.

| 리소스 | 비고 |
|---|---|
| [Pods overview](https://docs.runpod.io/pods/overview) | 제품 개념 |
| [Choose a Pod](https://docs.runpod.io/pods/choose-a-pod) | GPU 선택 가이드 |
| [Connect to a Pod](https://docs.runpod.io/pods/connect-to-a-pod) | SSH / Jupyter / VS Code |
| [Storage types](https://docs.runpod.io/pods/storage/types) | 위 3계층 모델 |
| [Network volumes](https://docs.runpod.io/pods/storage/create-network-volumes) | 공유 영구 스토리지 |
| [Templates](https://docs.runpod.io/pods/templates/overview) | 공식 및 커스텀 템플릿 |
| [Pricing](https://docs.runpod.io/pods/pricing) | 분 단위 요금, 절약 플랜 |
| [runpod/containers](https://github.com/runpod/containers/tree/main/official-templates) | 공식 템플릿의 Dockerfile: `base`, `pytorch`, `nvidia-pytorch`, `rocm`, `pytorch-cluster` |
| [runpod/runpodctl](https://github.com/runpod/runpodctl) | Pod 기동 및 관리용 CLI |

`runpod/containers` 는 Serverless 트랙과 겹치는 지점입니다. `runpod/base` 는 Pod 템플릿의 베이스이면서 동시에 Serverless `worker-template` 이 사용하는 이미지이기도 합니다.

### 대기 Pod — 실패하는 대신 GPU 를 기다리기

REST v2 생성에 `queue` 를 주면 *no instances currently available* 로 실패하는 대신 재고가 생길 때 배치됩니다. 2026-11-24 에 실습용 키로 실행했습니다 ([#111](https://github.com/litkhai/notes-on-runpod/issues/111)).

```bash
curl -X POST https://api.runpod.io/v2/pods -H "Authorization: Bearer $RUNPOD_API_KEY" \
  -H 'Content-Type: application/json' -d '{
  "name": "hol-q-now", "image": "runpod/base:1.0.2-ubuntu2404", "cloud": "SECURE",
  "gpu": {"id": "NVIDIA RTX 2000 Ada Generation", "count": 1}, "disk": 10,
  "queue": {"expiresAt": "2026-11-23T18:49:20Z", "allowedHours": {"monday": [9, 10, 11, 12]}}}'
```

| 단계 | 결과 |
|---|---|
| RTX 2000 Ada (Secure 재고 `NONE`) 로 생성 | `202` 와 대기 Pod 객체 — `status: QUEUED`, `podId: null` — 그리고 `Location: /v2/queued-pods/{id}` |
| `startsAt` 을 두 시간 뒤로 두고 생성 | 배치를 시도하지 않고 바로 `202 QUEUED` |
| `cpu` 와 `queue` 로 생성 | `400 queue is only supported for GPU pods` |
| 대기 중 11분 | `GET /v2/account/limits` 의 `spendRate.current` 0. `/v2/pods` 에 Pod 없음 |
| 그 뒤 | 스케줄러가 배치: `DEPLOYED`, `podId` 채워짐, `resolvedAt` 18:00:11 UTC. Pod 은 `RUNNING`, `spendRate.current` 0.241 — 이 순간부터 과금. 14초 뒤 삭제 |
| `DELETE /v2/queued-pods/{id}` | 미래 시작분은 `CANCELLED`, 이미 배치된 것은 `DEPLOYED` 그대로. 둘 다 204, 두 번째 DELETE 도 204 |

바뀌는 것:

- **재고를 위한 재시도 루프가 필요 없습니다.** 10월에는 재고 없는 종류가 생성 10번 중 10번 실패했고 (C25), 재고는 하루 종일 바뀌었습니다 (C27). 이 RTX 2000 Ada 는 전후로 `NONE` 이었는데도 그 사이에 배치됐습니다. `queue` 는 `POST /v2/pods` 에만 있으므로 A100·H100 을 기다리는 클러스터 실습 ([#93](https://github.com/litkhai/notes-on-runpod/issues/93)) 은 여전히 폴링합니다.
- **대기 Pod 은 배치되기 전까지 무료지만, 배치되면 묻지 않고 과금됩니다.** `expiresAt` (기본값이자 상한 30일) 이나 `allowedHours` 로 제한하고 `/v2/queued-pods` 를 지켜보세요. `notifyEmail` 은 계정의 주소여야 하며 여기서는 시도하지 않았습니다.
- **과금 기록은 늦게 올라옵니다.** 배치 5분 뒤에도 `/v2/billing/pods` 에 기록이 없었습니다. 실시간 신호는 `spendRate.current` 입니다.

### ⚠️ 시작하기 전에

콘솔에서 지출 한도(spending limit)를 설정하고, 실습이 끝나는 즉시 Pod 를 Terminate 하는 습관을 들이세요. 깜빡하고 켜둔 Pod 가 Runpod 청구서에서 가장 흔한 사고입니다.
