# Serverless Lab 06 — Autoscaling and Concurrency

[English](#english) | [한국어](#한국어)

---

## English

**Goal:** send the same burst of jobs to one queue endpoint under each scaler type and under per-worker concurrency, and see how many workers start, when, and when they stop.

**Time:** ~30 minutes · **Cost:** under one cent on a 2 vCPU CPU endpoint (2026-11-07)

### Files

| File | Role |
|---|---|
| `handler.py` | Probe worker shared with labs 07–08: sleeps, fails or streams on request; reports its worker id, uptime, and how many jobs it was running when this one started |
| `Dockerfile`, `requirements.txt` | `python:3.11-slim` + `runpod~=2.4.0` (1.12.0 until 2026-11-25); deployed from GitHub in the console for the 2026-11-07 runs |
| `burst.py` | Submits N jobs with `/run` at once, polls `/status` and `/health` until all finish |
| `results/*.json` | Every job's `delayTime`, `executionTime`, `workerId` and the handler's own timing |

### Setup

Endpoint `06-autoscaling`, deployed from this folder through the console's GitHub integration: CPU 2 vCPU / 8 GB, max workers 5, active workers 0, idle timeout 5 s, FlashBoot off. Two settings are changed between runs:

```bash
# scaler: PATCH the endpoint
curl -X PATCH https://api.runpod.io/v2/serverless/<id> -H "Authorization: Bearer $RUNPOD_API_KEY" \
     -H 'Content-Type: application/json' -d '{"scaling":{"type":"REQUEST_COUNT","requestCount":25}}'
# concurrency: PATCH the template env; the workers are replaced with new ones
curl -X PATCH https://api.runpod.io/v2/templates/<template_id> ... -d '{"env":{"CONCURRENCY":"4"}}'
python3 burst.py <id> --jobs 50 --seconds 2 --label request_count25_c4 --out results/request_count25_c4.json
```

The two scaler types, from the console: **Queue delay** adds a worker when a request has waited longer than N seconds; **Request count** keeps one worker per N requests in the queue and in progress.

### Results — 50 jobs of 2 s each (2026-11-07)

| Run | Scaler | Concurrency | Workers used | All done after | `delayTime` |
|---|---|---|---|---|---|
| `queue_delay_c1` | Queue delay, 4 s | 1 | 5 (3 at once, 2 more ~1.5 s later) | 42.6 s | 3.6–34.3 s |
| `request_count25_c1` | Request count, 25 | 1 | 2, the second retired after 13 jobs | 135.6 s | 3.1–132.0 s |
| `request_count25_c4` | Request count, 25 | 4 | 2, the first retired after 16 jobs | 36.0 s | 3.6–31.5 s |

The sum of `executionTime` was 110 s in every run; only how it was spread changed.

- **Queue delay went straight to the cap.** With 50 jobs waiting, every worker the endpoint allowed was busy within two seconds and each ran exactly 10 jobs.
- **Request count follows the backlog down, too.** 50 queued over 25 gave two workers; once the queue fell under 25 one of them was retired, and a single worker ran the remaining 37 jobs alone for another 85 s. Set the value for the backlog you can tolerate per worker, not for the peak.
- **Concurrency multiplied a worker's throughput.** With `CONCURRENCY=4` the same two workers ran four jobs each at a time (`running_at_start` up to 4) and finished in 36 s instead of 136 s. For I/O-bound or batching handlers this is the cheapest scale-out: more work per billed worker-second.
- **One-at-a-time workers lose ~1.3 s between jobs.** A worker with concurrency 1 started a 2 s job every 3.3–3.6 s. The gap is the SDK fetching the next job; short jobs pay it proportionally more.
- **Every first job paid ~3 s of start-up.** `delayTime` never went below 3.1 s, and each worker's uptime was ~2.5 s at its first job: even a worker shown as *idle* starts its container on demand.

Things noticed on the way:

- After the build, `/health` showed **five idle workers** — as many as the max — and kept showing `idle: 5` for ~20 s after jobs started running. Treat `/health` as late by tens of seconds.
- Changing the template env replaced all workers (new worker ids) without a new build.
- `GET /v1/templates/<id>` returned 404 for this GitHub-built template, while `PATCH` on the same id worked (REST v1; the curl lines above are the REST v2 form, not re-run — [#101](https://github.com/litkhai/notes-on-runpod/issues/101)).


### Re-run on SDK 2.4.0 (2026-11-25)

The same 50 jobs of 2 s, with the probe built on `runpod==2.4.0` (`docker.io/litkhai/runpod-hols-probe:sdk2.4.0`) on endpoints created over REST v2 (CPU `cpu5g`, 2 vCPU / 8 GB, idle timeout 5 s, FlashBoot off), one endpoint per setting, two minutes of warm-up before each burst ([#138](https://github.com/litkhai/notes-on-runpod/issues/138)). A control ran the 1.12.0 probe (`…:sdk1.12.0`) the same way.

| Run | 1.12.0, 2026-11-07 | 2.4.0, 2026-11-25 | 1.12.0 control, 2026-11-25 |
|---|---|---|---|
| `queue_delay_c1` | 42.6 s, 5 workers | 64.7 s, 2 workers | 93.1 s, 2 workers |
| `request_count25_c1` | 135.6 s | 100.5 s | — |
| `request_count25_c4` | 36.0 s | 31.5 s | — |
| One worker, next 2 s job starts every | 3.23–3.68 s | **2.32–2.76 s** | 3.24–3.55 s |

- **2.4 took about a second off every job.** A concurrency-1 worker started its next 2 s job every 2.33 s (median) instead of 3.34 s; the control on the same day and setup kept 3.34 s. 2.4 frees a job's slot before its result is uploaded and takes the next job meanwhile, so the ~1.3 s gap became ~0.3 s. On the same two workers the burst finished in 64.7 s instead of 93.1 s.
- **Only two workers ran jobs on the new endpoints, with either SDK.** Up to six more cycled between initialising and idle without taking a job. The 2026-11-07 endpoint had five workers ready after its build; why fresh REST endpoints held at two was not found.
  Re-checked 2026-11-26 ([#147](https://github.com/litkhai/notes-on-runpod/issues/147)) with 30 jobs of 10 s on fresh REST endpoints (SDK 2.4.0 probe, `cpu5g` 2 vCPU, queue delay 4 s): `workers.max` 3, 5 and 8 reached 3, 4 and 5 running workers and finished in 107, 77 and 68 s. The two-worker ceiling did not recur; with 2 s jobs the backlog may simply have drained before more workers were needed.
- **Changing the template env did not reach an endpoint created over REST.** The create copies the template into the endpoint (`templateId` reads back `null`), so `PATCH /v2/templates/{id}` left the workers unchanged — unlike the GitHub-built template above. Each setting got its own endpoint instead.
- **REST rejects `idleTimeout` with request-count scaling:** `idleTimeout does not apply to queue-based endpoints scaling on requestCount` (400).

### Re-run on SDK 2.4.1 (2026-12-10)

The same 50 jobs of 2 s, with the probe worker (`handler.py` unchanged) on `runpod==2.4.1`, installed at start on `python:3.11-slim` (no new image), on REST v2 endpoints: CPU `cpu3c` 2 vCPU, `QUEUE_DELAY` 4 s, idle timeout 5 s, FlashBoot `OFF` read back ([#196](https://github.com/litkhai/notes-on-runpod/issues/196)); `workers.max` 5, one minute after a warm-up job. Results in `results/sdk2.4.1_queue_delay_c1.json`.

- Finished in **60.5 s**; four workers took jobs (17, 15, 11 and 7), five ran at the peak. `delayTime` 19.2–54.2 s: the warm worker had already scaled down, so the burst started cold.
- **A concurrency-1 worker started its next 2 s job every 2.23 s** (median, 2.19–2.30 s), as on 2.4.0 (2.33 s).
- The two-worker ceiling of 2026-11-25 did not recur.

### Re-run on SDK 2.5.0 (2026-12-14)

Same 50 jobs, probe worker on `runpod==2.5.0`, same endpoints and settings as the 2.4.1 run ([#198](https://github.com/litkhai/notes-on-runpod/issues/198)); `results/sdk2.5.0_queue_delay_c1.json`. Finished in 65.1 s on four workers (18, 17, 13 and 2 jobs), `delayTime` 21.7–60.4 s (cold start); next 2 s job every 2.24 s (median), as on 2.4.1.

---

## 한국어

**목표:** 같은 양의 작업을 큐 엔드포인트 하나에 스케일러 유형별로, 그리고 워커당 동시성을 바꿔 보내서, 워커가 몇 개 언제 뜨고 언제 내려가는지 본다.

**시간:** 약 30분 · **비용:** 2 vCPU CPU 엔드포인트에서 1센트 미만 (2026-11-07)

### 파일

| 파일 | 역할 |
|---|---|
| `handler.py` | 실습 07–08 과 같이 쓰는 프로브 워커: 요청에 따라 대기·실패·스트리밍하고, 워커 id, 가동 시간, 이 작업이 시작될 때 처리 중이던 작업 수를 보고 |
| `Dockerfile`, `requirements.txt` | `python:3.11-slim` + `runpod~=2.4.0` (2026-11-25 전까지 1.12.0). 2026-11-07 실행은 콘솔에서 GitHub 로 배포 |
| `burst.py` | `/run` 으로 작업 N 개를 한꺼번에 보내고, 모두 끝날 때까지 `/status` 와 `/health` 를 확인 |
| `results/*.json` | 작업별 `delayTime`, `executionTime`, `workerId` 와 핸들러가 잰 시각 |

### 준비

엔드포인트 `06-autoscaling`, 이 폴더를 콘솔의 GitHub 연동으로 배포: CPU 2 vCPU / 8 GB, 최대 워커 5, 활성 워커 0, 유휴 타임아웃 5초, FlashBoot 끔. 실행 사이에 두 설정을 바꾼다:

```bash
# 스케일러: 엔드포인트를 PATCH
curl -X PATCH https://api.runpod.io/v2/serverless/<id> -H "Authorization: Bearer $RUNPOD_API_KEY" \
     -H 'Content-Type: application/json' -d '{"scaling":{"type":"REQUEST_COUNT","requestCount":25}}'
# 동시성: 템플릿 env 를 PATCH; 워커가 새 워커로 교체된다
curl -X PATCH https://api.runpod.io/v2/templates/<template_id> ... -d '{"env":{"CONCURRENCY":"4"}}'
python3 burst.py <id> --jobs 50 --seconds 2 --label request_count25_c4 --out results/request_count25_c4.json
```

콘솔이 설명하는 두 스케일러: **Queue delay** 는 요청이 N 초 넘게 기다리면 워커를 더하고, **Request count** 는 대기·처리 중인 요청 N 개마다 워커 하나를 유지한다.

### 결과 — 2초짜리 작업 50개 (2026-11-07)

| 실행 | 스케일러 | 동시성 | 쓴 워커 | 모두 끝난 시점 | `delayTime` |
|---|---|---|---|---|---|
| `queue_delay_c1` | Queue delay, 4초 | 1 | 5 (3개 동시, 2개는 약 1.5초 뒤) | 42.6초 | 3.6–34.3초 |
| `request_count25_c1` | Request count, 25 | 1 | 2, 두 번째는 13건 뒤 내려감 | 135.6초 | 3.1–132.0초 |
| `request_count25_c4` | Request count, 25 | 4 | 2, 첫 번째는 16건 뒤 내려감 | 36.0초 | 3.6–31.5초 |

`executionTime` 의 합은 모든 실행에서 110초였다. 바뀐 것은 그것이 어떻게 나뉘었는지뿐이다.

- **Queue delay 는 곧바로 상한까지 갔다.** 50건이 대기하자 허용된 워커 전부가 2초 안에 일을 시작했고 각자 정확히 10건씩 처리했다.
- **Request count 는 줄어드는 대기열도 따라간다.** 50건 ÷ 25 로 워커 둘이 떴다가, 대기열이 25 아래로 내려가자 하나가 내려갔고, 남은 37건을 워커 하나가 85초 더 혼자 처리했다. 값은 최대치가 아니라 워커 하나가 감당해도 되는 대기량에 맞춰 정한다.
- **동시성은 워커 하나의 처리량을 곱했다.** `CONCURRENCY=4` 에서 같은 워커 둘이 각자 네 건씩 동시에 처리했고 (`running_at_start` 최대 4), 136초 대신 36초에 끝났다. I/O 위주이거나 배치로 묶는 핸들러에는 가장 싼 확장이다 — 청구되는 워커-초당 처리량이 늘어난다.
- **한 번에 하나씩 처리하는 워커는 작업 사이에 약 1.3초를 잃는다.** 동시성 1 워커는 2초짜리 작업을 3.3–3.6초마다 시작했다. 다음 작업을 가져오는 SDK 의 시간이고, 짧은 작업일수록 비중이 크다.
- **첫 작업은 모두 약 3초의 기동 시간을 냈다.** `delayTime` 은 3.1초 밑으로 내려가지 않았고, 각 워커의 첫 작업 시점 가동 시간은 약 2.5초였다. *idle* 로 보이는 워커도 요청이 와야 컨테이너를 띄운다.

진행 중에 본 것:

- 빌드 뒤 `/health` 는 **idle 워커 5개** — 최대치만큼 — 를 보였고, 작업이 돌기 시작한 뒤에도 약 20초 동안 `idle: 5` 를 유지했다. `/health` 는 수십 초 늦는다고 보자.
- 템플릿 env 를 바꾸자 새 빌드 없이 워커가 모두 교체됐다 (새 워커 id).
- 이 GitHub 빌드 템플릿에 `GET /v1/templates/<id>` 는 404 를 돌려줬지만, 같은 id 로 `PATCH` 는 됐다 (REST v1. 위 curl 은 REST v2 형태이며 다시 실행하지 않음 — [#101](https://github.com/litkhai/notes-on-runpod/issues/101)).


### SDK 2.4.0 재실행 (2026-11-25)

같은 2초짜리 작업 50개를 `runpod==2.4.0` 으로 빌드한 프로브 (`docker.io/litkhai/runpod-hols-probe:sdk2.4.0`) 로 돌렸다. 엔드포인트는 REST v2 로 만들었고 (CPU `cpu5g`, 2 vCPU / 8 GB, 유휴 타임아웃 5초, FlashBoot 끔), 설정마다 따로 만들어 버스트 전에 2분씩 워커를 준비시켰다 ([#138](https://github.com/litkhai/notes-on-runpod/issues/138)). 대조군으로 1.12.0 프로브 (`…:sdk1.12.0`) 를 같은 방식으로 돌렸다.

| 실행 | 1.12.0, 2026-11-07 | 2.4.0, 2026-11-25 | 1.12.0 대조군, 2026-11-25 |
|---|---|---|---|
| `queue_delay_c1` | 42.6초, 워커 5개 | 64.7초, 워커 2개 | 93.1초, 워커 2개 |
| `request_count25_c1` | 135.6초 | 100.5초 | — |
| `request_count25_c4` | 36.0초 | 31.5초 | — |
| 워커 하나가 다음 2초 작업을 시작하는 간격 | 3.23–3.68초 | **2.32–2.76초** | 3.24–3.55초 |

- **2.4 는 작업마다 약 1초를 줄였다.** 동시성 1 워커가 2초 작업을 3.34초가 아니라 2.33초 (중앙값) 마다 시작했고, 같은 날 같은 설정의 대조군은 3.34초 그대로였다. 2.4 는 결과를 올리기 전에 슬롯을 비우고 그동안 다음 작업을 받으므로, 약 1.3초이던 간격이 약 0.3초가 됐다. 같은 워커 2개로 버스트가 93.1초 대신 64.7초에 끝났다.
- **새 엔드포인트에서는 SDK 와 상관없이 워커 2개만 작업을 받았다.** 나머지 최대 6개는 작업을 받지 않고 초기화와 idle 을 오갔다. 2026-11-07 엔드포인트는 빌드 뒤 워커 5개가 준비돼 있었다. 새 REST 엔드포인트가 2개에 머문 이유는 찾지 못했다.
  2026-11-26 다시 확인 ([#147](https://github.com/litkhai/notes-on-runpod/issues/147)): 새 REST 엔드포인트(SDK 2.4.0 프로브, `cpu5g` vCPU 2개, 큐 지연 4초)에 10초 작업 30개를 보냈더니 `workers.max` 3, 5, 8 에서 실행 워커가 3, 4, 5 개까지 늘었고 107, 77, 68초에 끝났다. 워커 2개 한계는 다시 나타나지 않았다. 2초 작업에서는 워커가 더 필요해지기 전에 큐가 비었을 수 있다.
- **템플릿 env 를 바꿔도 REST 로 만든 엔드포인트에는 반영되지 않았다.** 생성 시 템플릿을 엔드포인트에 복사하므로 (`templateId` 를 다시 읽으면 `null`), `PATCH /v2/templates/{id}` 는 워커를 바꾸지 않았다. 위의 GitHub 빌드 템플릿과 다르다. 그래서 설정마다 엔드포인트를 따로 만들었다.
- **REST 는 요청 수 스케일링에 `idleTimeout` 을 주면 거부한다:** `idleTimeout does not apply to queue-based endpoints scaling on requestCount` (400).

### SDK 2.4.1 재실행 (2026-12-10)

같은 2초짜리 작업 50개. 프로브 워커 (`handler.py` 그대로) 를 `runpod==2.4.1` 로 돌렸다. 새 이미지 없이 `python:3.11-slim` 에서 시작할 때 설치했고, REST v2 엔드포인트는 CPU `cpu3c` vCPU 2개, `QUEUE_DELAY` 4초, 유휴 타임아웃 5초, FlashBoot `OFF` 로 읽힘 ([#196](https://github.com/litkhai/notes-on-runpod/issues/196)). `workers.max` 5, 준비 작업 1분 뒤. 결과는 `results/sdk2.4.1_queue_delay_c1.json`.

- **60.5초**에 끝났다. 워커 네 개가 작업을 받았고 (17, 15, 11, 7개), 최대 다섯 개가 실행 중이었다. `delayTime` 19.2–54.2초: 준비된 워커가 이미 내려가 있어 버스트가 콜드로 시작했다.
- **동시성 1 워커는 다음 2초 작업을 2.23초마다 시작했다** (중앙값, 2.19–2.30초). 2.4.0 (2.33초) 과 같다.
- 2026-11-25 의 워커 2개 한계는 다시 나타나지 않았다.

### SDK 2.5.0 재실행 (2026-12-14)

같은 작업 50개, 프로브 워커를 `runpod==2.5.0` 으로, 2.4.1 실행과 같은 엔드포인트·설정 ([#198](https://github.com/litkhai/notes-on-runpod/issues/198)). `results/sdk2.5.0_queue_delay_c1.json`. 워커 네 개 (작업 18, 17, 13, 2개) 로 65.1초에 끝났고, `delayTime` 21.7–60.4초 (콜드 스타트). 다음 2초 작업은 2.24초마다 (중앙값) 시작해 2.4.1 과 같다.
