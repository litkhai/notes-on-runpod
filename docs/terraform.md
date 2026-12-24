---
layout: default
title: Terraform
permalink: /terraform/
---

# Terraform

<div class="lang" data-lang="en" markdown="1">

## English

Everything the Serverless and Pod tracks do by hand in the console, done declaratively instead.

| Lab | Creates | Cost while idle |
|---|---|---|
| [01-endpoint](https://github.com/litkhai/notes-on-runpod/tree/main/terraform/01-endpoint) | `runpod_template` + `runpod_serverless_endpoint` | **None** — `workers_min = 0` |
| [02-pod](https://github.com/litkhai/notes-on-runpod/tree/main/terraform/02-pod) | `runpod_pod` (+ optional `runpod_network_volume`) | **Billed per minute** |

### Provider 2.0.0 (REST v2)

Provider 1.0.8 called REST v1, which Runpod retired on 2026-11-15. Both labs now pin `= 2.0.0` (2026-10-27), a rebuild on REST v2 that does not accept 1.x configurations ([#115](https://github.com/litkhai/notes-on-runpod/issues/115)). The resource for an endpoint is `runpod_serverless_endpoint`; it takes GPU *pools* (`gpu_pools = ["ADA_24", "AMPERE_16"]`), and `endpoint_type`, `scaling_type` and `scaling_value` are required. A Pod takes `image`, `disk`, `cloud`, and its volume as `persistent_volume = { size, path }` or `network_volumes = [{ volume_id, path }]`.

Run on 2026-11-24 with Terraform 1.17.2 and the scoped lab key (GraphQL None):

| Run | Result |
|---|---|
| `01-endpoint` apply | Template and endpoint created; one `/run` returned `Hello, Terraform 2.0.0!` on an RTX 4090 (cold start 25.4 s, execution 155 ms); `plan` after apply: no changes; `destroy` removed both |
| `02-pod`, Pod volume | RTX 2000 Ada as asked (USD 0.24/hr), `/workspace` a 20 GB Pod volume; JupyterLab answered on its proxy URL; `plan`: no changes; destroyed after 5 minutes |
| `02-pod`, network volume | 20 GB volume and Pod in EU-RO-1, volume at `/workspace`; `plan`: no changes; both destroyed |

What changed against the 1.0.8 notes below:

- **The 1.0.8 workarounds are gone.** No `readme = ""`, `ports` or `network_volume_id = ""` to dodge "inconsistent result after apply", and no `ignore_changes = [machine_id]` — `plan` showed no changes right after every `apply` without them.
- **`gpu_type_id` is sent.** 1.0.8 dropped it and Pods came up as RTX 4090; 2.0.0 gave the RTX 2000 Ada that was asked for.
- **A key without GraphQL works.** The provider still reads a few deprecated attributes (`machine_id`, `volume_encrypted`, the template `readme`, endpoint `users`) from GraphQL. With GraphQL None that read answered 401, and the provider reported it as a warning and left those attributes null.
- **An old template name can be refused.** The first `apply` created the template, then the endpoint failed with `400 endpoint template names must be unique`. The same happens with a direct REST call; a fresh name works. The default `template_name` is now `hol-hello-worker-v2`.
- **SSH: `ssh.direct` took over four minutes** to appear (EUR-IS-1). sshd answered; login was not tried then, on the belief that the key on this machine was not registered on the account. That belief was wrong: on 2026-11-26 the account key reached the Pod and login worked ([#156](https://github.com/litkhai/notes-on-runpod/issues/156)).

**Default image `runpod/pytorch:2.2.0-cu1281-torch291-ubuntu2404` since 2026-11-26** ([#143](https://github.com/litkhai/notes-on-runpod/issues/143)); 1.0.7 before. Same CUDA 12.8 and torch 2.9.1. `terraform validate` passed; `apply` was not re-run. The image itself was checked on REST v2 GPU Pods (L4, Secure): SSH, `torch.cuda.is_available()` and a CUDA matmul, and JupyterLab on the 8888 proxy 126 s after create with `startJupyter`.

**SSH login with `apply`, 2026-11-26** ([#156](https://github.com/litkhai/notes-on-runpod/issues/156)). RTX 4090 in EU-RO-1 at $0.89/hr, default image 2.2.0 (an attempt 18 s earlier found no capacity on four GPU types). `ssh.direct` appeared 102 s after `apply` began and the first login with this machine's `~/.ssh/id_ed25519` worked: `nvidia-smi` showed the RTX 4090 with driver 595.112.07, torch 2.9.1+cu128 ran a CUDA matmul. Nothing in this config sends a key; the container's PID 1 had `PUBLIC_KEY` set and `authorized_keys` held two keys, so the account's key reaches the Pod. The 2026-11-24 note that the key was not registered was wrong. `destroy` removed the Pod; 109 s in all, about USD 0.03.

The rest of this page describes provider 1.0.8 and stays as the record of the October runs.

### Provider 2.2.0 (2026-12-14)

2.1.0 (2026-12-10) and 2.2.0 (2026-12-11) are GitHub releases of `runpod/terraform-provider-runpod`, but the Terraform Registry still served 2.0.0 as the newest on 2026-12-14, so `init -upgrade` with `= 2.2.0` fails. The labs stay on `= 2.0.0`. The run used the `darwin_arm64` zip from the 2.2.0 release (checksum matched its `SHA256SUMS`) through a `filesystem_mirror` in a CLI config; Terraform 1.17.2, the lab key without GraphQL ([#200](https://github.com/litkhai/notes-on-runpod/issues/200)). Record: [`provider_2.2.0_2026-12-14.json`](https://github.com/litkhai/notes-on-runpod/blob/main/terraform/results/provider_2.2.0_2026-12-14.json).

| Step | Result |
|---|---|
| 2.0.0 configuration planned on 2.2.0 | `02-pod` and `01-endpoint`: exit code 0, no change |
| Rename an existing Pod (created on 2.0.0) | Applied in 2.6 s, but the plan also showed `env` changing and **the container restarted**: PID 1 was 21 s old before and 23 s old about 25 s later, and the SSH address changed. The changelog says a rename no longer restarts |
| Rename a Pod created on 2.2.0 (2026-12-24, [#208](https://github.com/litkhai/notes-on-runpod/issues/208)) | **Restarted too.** `name` was the only configured value that changed. PID 1 was 84 s old before; 31 s later it was 24 s old, a file written to `/root` was gone and the SSH address had changed. By the 2.2.0 source, a rename leaves out `image` and an unchanged `env` but still sends `disk`, `ports` and `mounts`; which of them restarts the container was not isolated |
| `wait_for_ready = true` added to that Pod | In-place, no restart (PID 1 26 s → 44 s) |
| New Pod with `wait_for_ready = true` | `apply` took 110.9 s (2.1 s without it) and SSH answered 3 s later, `nvidia-smi` included |
| `01-endpoint` on 2.2.0 | One `/runsync`: `Hello, Terraform!` in 32.4 s (cold start); `destroy` 5.8 s |
| Warning on every plan | `API returned status 401` from "the GraphQL shim": the provider reads the deprecated `machine_id` and `volume_encrypted` (Pod) and `users` (endpoint) from GraphQL and reports them as null with a key without GraphQL. Same warning as on 2.0.0; not an error |

**JupyterLab after `wait_for_ready`, 2026-12-24** ([#208](https://github.com/litkhai/notes-on-runpod/issues/208)). `apply` took 77.3 s on an RTX 2000 Ada. With a browser or curl User-Agent, `/api` answered 200 within 3 s of `apply` returning, and `/` went from 404 to a redirect to `/lab` within 10 s. Python's default User-Agent got 403 (Cloudflare "Access denied") for all 65 s of probing, on the same Pod at the same time. That explains the five minutes of 403 on 2026-12-14: set a User-Agent when a script calls the proxy. The notebook UI was not opened in a browser. The Pod ran under 5 minutes at $0.24/hr, about USD 0.02. Record: [`provider_2.2.0_2026-12-24.json`](https://github.com/litkhai/notes-on-runpod/blob/main/terraform/results/provider_2.2.0_2026-12-24.json).

### Read this first — two blocking issues

<div class="danger" markdown="1">
**1. Terraform 1.5.x cannot install this provider.**

```
error decoding signing key: openpgp: invalid data: armor invalid
```

You need **Terraform 1.6+**; verified on 1.15.8. Homebrew's `terraform` formula is frozen at 1.5.7 after the BUSL licence change, so `brew install terraform` gives you a version that will not work. Use `brew install hashicorp/tap/terraform`.
</div>

<div class="danger" markdown="1">
**2. Provider v1.0.9 is published but unusable.**

Its `endpoint_jobs` and `endpoint_workers` data sources declare an attribute with none of `Required`, `Optional` or `Computed` set, so Terraform cannot load the provider schema at all. Every command fails — `validate`, `plan` and `apply` alike:

```
Error converting data source schema: The schema for the data source
"runpod_endpoint_workers" couldn't be converted into a usable type.
AttributeName("workers"): must have Required, Optional, or Computed set..
```

These labs pin **exactly** `= 1.0.8`. A range like `~> 1.0.8` would silently resolve to 1.0.9 and break.
</div>

### The 1.0.8 vs 1.0.9 schema difference

The provider's own examples target 1.0.9 and will not work on 1.0.8:

| | v1.0.8 (used here) | v1.0.9 (broken) |
|---|---|---|
| `runpod_endpoint` image | via `template_id` → `runpod_template` | `image_name` directly |
| GPU selection | `gpu_type_ids` (list, priority order) | `gpu_type_id` (single string) |

On 1.0.8 an endpoint is a two-resource affair — register a template holding the image, then point an endpoint at it. That mirrors the console more faithfully, and one template can back several endpoints.

Also, the upstream `examples/network_volume/main.tf` sets `type = ...` on `runpod_network_volume`, but no such attribute exists in 1.0.8 (it has `storage_tier`). Treat the upstream examples as sketches, not working code.

### Verified against the live API

Read-only calls and `terraform plan` against a real key — nothing created, nothing billed:

| Check | Result |
|---|---|
| `terraform init` on 1.15.8 | Provider `= 1.0.8` installs cleanly |
| `terraform validate`, both labs | Success |
| `terraform plan` on `01-endpoint` | `Plan: 2 to add, 0 to change, 0 to destroy` |
| `gpu_type_ids` defaults | Both appear in the live catalogue of 48 GPU types |
| `data_center_id` default (then `US-KS-2`) | `US-KS-2` exists among 49, `global_network = true`; now `EU-RO-1`, see below |

Reaching "2 to add" is the meaningful part: the provider authenticates, the schema matches, and nothing is rejected. Only `apply` creates resources.

**`apply` and `destroy` on `01-endpoint`, 2026-10-11** (Terraform 1.16.4, provider 1.0.8): both resources created, `plan` straight after showed no changes, `destroy` left the account empty. It needed two workarounds:

| What happened | Fix in `main.tf` |
|---|---|
| `Provider produced inconsistent result after apply` on `runpod_template` — `.readme`, `.container_registry_auth_id`, `.ports` came back filled in; the template was left tainted | `readme = ""`, `container_registry_auth_id = ""`, `ports = ["8888/http", "22/tcp"]` (`[]` is not kept) |
| Same on `runpod_endpoint` for `.network_volume_id` | `network_volume_id = ""` |

The image must be one the template can pull on its own: a console-built `registry.runpod.net` image fails with `Failed to get Hub registry auth`.

**Serving a request on `01-endpoint`, 2026-10-20** (same Terraform and provider, image `docker.io/litkhai/hello-worker:v1.0.0` built from Lab 01 with `--platform linux/amd64` and pushed to Docker Hub): `apply` created both resources in 1 s each. One `/run` with `{"input": {"name": "Terraform"}}` came back `COMPLETED` with `{"greeting": "Hello, Terraform!"}`, `delayTime` 6,280 ms and `executionTime` 57 ms, on an RTX 4090 — the first entry in `gpu_type_ids`. The worker log showed the pull by digest, all seven SDK 1.12.0 fitness checks passing, then `Started.` and `Finished.` for the job. `destroy` removed both; no template or endpoint named `hol-hello-worker` remained and `currentSpendPerHr` was 0.

**`apply` and `destroy` on `02-pod`, 2026-10-16** (Terraform 1.16.4, provider 1.0.8, image `runpod/pytorch:1.0.7-cu1281-torch291-ubuntu2404`): three runs, all destroyed, account left with no Pod, no network volume and `currentSpendPerHr` 0.

| Run | Result |
|---|---|
| Without a network volume | `Apply complete` in 2 s; SSH port public after about 3 min; `ssh root@<ip> -p <port>` worked, `nvidia-smi` and `torch.cuda.is_available()` True; `destroy` clean |
| With a 20 GB network volume in `EU-RO-1` | Volume and Pod created; the Pod landed in `EU-RO-1` with the volume mounted at `/workspace` (network filesystem), a file written and read back; `destroy` removed both |
| With `lifecycle { ignore_changes = [machine_id] }` | `plan` right after `apply` showed no resource change, only output values |

What it showed:

| Finding | Consequence |
|---|---|
| **`gpu_type_id` is not sent.** The provider's create request carries no GPU field, so Runpod picks by availability (`gpuTypePriority` defaults to `availability`) | Asked for RTX A4500 ($0.25/hr); every Pod came up as RTX 4090 at $0.89/hr, while state still said A4500. Read `cost_per_hr` after `apply` |
| **`machine_id` drifts.** Read stores the machine the Pod landed on; the attribute is Optional, not Computed | Without the `ignore_changes` above, every `plan` after `apply` proposes an in-place update |
| **`start_ssh` / `start_jupyter` are not sent either** | SSH worked anyway — the image exposes port 22 by default. Jupyter was not checked |
| **The volume's data center must support storage.** `US-KS-2`, the previous default, reported `storageSupport = false` | Default changed to `EU-RO-1`. Check `dataCenters { id storageSupport }` before applying |

**Jupyter: verified 2026-11-26** ([#161](https://github.com/litkhai/notes-on-runpod/issues/161)) with provider 2.0.0, which now sends `start_jupyter` (default `true`): RTX 2000 Ada in EU-RO-1 at $0.24/hr (the first GPU with stock), the 8888 proxy served the *Jupyter Server* login page 126 s after `apply`, the Pod read back `ports` `8888/http`, `22/tcp`; `destroy` clean, 133 s in all, about USD 0.01.

<div class="note" markdown="1">
Don't guess GPU or data-center IDs. Read them from `data "runpod_data_centers"` and `data "runpod_gpu_types"` — a data-source-only config creates nothing on `apply`.
</div>

### Lessons from the first apply

From running `apply` → request → `destroy` on `01-endpoint`, 2026-10-11:

| Lesson | What showed it |
|---|---|
| **`plan` passing does not mean `apply` will.** `plan` validates the config against the schema; only `apply` sees what the API sends back | `plan` said `2 to add`; `apply` then failed twice on values the API filled in |
| **A failed `apply` can still create a real resource.** After the error, check `terraform state list` and the account, not just the exit code | The template existed in the account and sat in state as `tainted`; the next `apply` replaced it and `destroy` removed it |
| **Find Optional-but-not-Computed attributes before applying.** `terraform providers schema -json` lists them; if the API fills one in, set it explicitly to the value the API returns | `readme`, `container_registry_auth_id`, `ports`, `network_volume_id` |
| **Check for drift right after `apply`.** `terraform plan -detailed-exitcode` returns 0 when config and live state agree | Returned 0 after the fixes |
| **Confirm the account is empty after `destroy`.** List templates and endpoints, and read `myself { currentSpendPerHr }` | No `hol-*` template, no extra endpoint, spend 0 |
| **Use an image the template can pull on its own.** Console GitHub builds land in `registry.runpod.net`, which only serves the templates the console created | `Failed to get Hub registry auth` on every worker |

### Authentication

The provider reads `RUNPOD_API_KEY` from the environment, so no key goes in any `.tf` or `.tfvars` file. The provider block is deliberately empty:

```hcl
provider "runpod" {}
```

### Workflow

```bash
cd terraform/01-endpoint
cp terraform.tfvars.example terraform.tfvars   # set your image_name
set -a; . ../../.env; set +a

terraform init
terraform plan       # always read this before applying
terraform apply
terraform output test_command

terraform destroy    # when finished
```

### State files

`terraform.tfstate` records everything the provider returned, in plaintext. The repo `.gitignore` covers `*.tfstate*`, `*.tfvars` and `.terraform/`, while deliberately keeping `.terraform.lock.hcl` — it pins provider hashes and belongs in version control.

<div class="warn" markdown="1">
Not a hypothetical concern: the official Runpod provider repo has `examples/pytorch/terraform.tfstate` committed. Do not copy that habit.
</div>

[Full track in the repo →](https://github.com/litkhai/notes-on-runpod/tree/main/terraform)

</div>

<div class="lang" data-lang="ko" markdown="1">

## 한국어

Serverless 와 Pod 트랙에서 콘솔로 직접 하던 작업을 선언적으로 처리합니다.

| 실습 | 생성 대상 | 유휴 시 비용 |
|---|---|---|
| [01-endpoint](https://github.com/litkhai/notes-on-runpod/tree/main/terraform/01-endpoint) | `runpod_template` + `runpod_serverless_endpoint` | **없음** — `workers_min = 0` |
| [02-pod](https://github.com/litkhai/notes-on-runpod/tree/main/terraform/02-pod) | `runpod_pod` (+ 선택적 `runpod_network_volume`) | **분 단위 과금** |

### 프로바이더 2.0.0 (REST v2)

프로바이더 1.0.8 은 REST v1 을 호출했는데, Runpod 이 2026-11-15 에 폐기했습니다. 두 실습은 이제 REST v2 기반으로 새로 만든 `= 2.0.0` (2026-10-27) 에 고정하며, 이 버전은 1.x 구성을 받지 않습니다 ([#115](https://github.com/litkhai/notes-on-runpod/issues/115)). 엔드포인트 리소스는 `runpod_serverless_endpoint` 이고, GPU *풀* (`gpu_pools = ["ADA_24", "AMPERE_16"]`) 을 받으며 `endpoint_type`, `scaling_type`, `scaling_value` 가 필수입니다. Pod 은 `image`, `disk`, `cloud` 를 받고, 볼륨은 `persistent_volume = { size, path }` 또는 `network_volumes = [{ volume_id, path }]` 로 줍니다.

2026-11-24 에 Terraform 1.17.2 와 scoped 실습용 키 (GraphQL None) 로 실행했습니다.

| 실행 | 결과 |
|---|---|
| `01-endpoint` apply | 템플릿과 엔드포인트 생성. `/run` 한 번이 RTX 4090 에서 `Hello, Terraform 2.0.0!` 를 돌려줌 (콜드 스타트 25.4초, 실행 155 ms). apply 직후 `plan`: 변경 없음. `destroy` 로 둘 다 삭제 |
| `02-pod`, Pod 볼륨 | 요청한 RTX 2000 Ada (시간당 USD 0.24), `/workspace` 는 20 GB Pod 볼륨. JupyterLab 이 프록시 URL 로 응답. `plan`: 변경 없음. 5분 뒤 삭제 |
| `02-pod`, 네트워크 볼륨 | EU-RO-1 에 20 GB 볼륨과 Pod, 볼륨은 `/workspace`. `plan`: 변경 없음. 둘 다 삭제 |

아래 1.0.8 기록과 달라진 점:

- **1.0.8 우회책이 필요 없습니다.** "inconsistent result after apply" 를 피하려던 `readme = ""`, `ports`, `network_volume_id = ""` 도, `ignore_changes = [machine_id]` 도 없이 매번 apply 직후 `plan` 이 변경 없음이었습니다.
- **`gpu_type_id` 가 전달됩니다.** 1.0.8 은 이 값을 빠뜨려 Pod 이 RTX 4090 으로 떴지만, 2.0.0 은 요청한 RTX 2000 Ada 를 줬습니다.
- **GraphQL 권한이 없는 키로도 됩니다.** 프로바이더는 아직 일부 폐기 예정 속성 (`machine_id`, `volume_encrypted`, 템플릿 `readme`, 엔드포인트 `users`) 을 GraphQL 로 읽습니다. GraphQL None 에서는 그 읽기가 401 이었고, 프로바이더는 경고만 내고 해당 속성을 null 로 두었습니다.
- **예전 템플릿 이름이 거부될 수 있습니다.** 첫 `apply` 는 템플릿을 만든 뒤 엔드포인트에서 `400 endpoint template names must be unique` 로 실패했습니다. REST 를 직접 호출해도 같고, 새 이름은 됩니다. `template_name` 기본값을 `hol-hello-worker-v2` 로 바꿨습니다.
- **SSH: `ssh.direct` 가 나타나기까지 4분 넘게 걸렸습니다** (EUR-IS-1). sshd 는 응답했지만, 이 머신의 키가 계정에 등록돼 있지 않다고 보고 로그인은 시도하지 않았습니다. 그 판단은 틀렸습니다. 2026-11-26 에 계정의 키가 Pod 에 들어갔고 로그인이 됐습니다 ([#156](https://github.com/litkhai/notes-on-runpod/issues/156)).

**2026-11-26 부터 기본 이미지는 `runpod/pytorch:2.2.0-cu1281-torch291-ubuntu2404`** ([#143](https://github.com/litkhai/notes-on-runpod/issues/143)). 그전에는 1.0.7. CUDA 12.8, torch 2.9.1 은 같다. `terraform validate` 는 통과했고 `apply` 는 다시 하지 않았다. 이미지 자체는 REST v2 GPU Pod (L4, Secure) 에서 확인했다. SSH, `torch.cuda.is_available()` 와 CUDA 행렬곱, `startJupyter` 로 만든 뒤 126초에 8888 프록시의 JupyterLab.

**`apply` 후 SSH 로그인, 2026-11-26** ([#156](https://github.com/litkhai/notes-on-runpod/issues/156)). EU-RO-1 의 RTX 4090, 시간당 $0.89, 기본 이미지 2.2.0 (18초 전 시도에서는 GPU 4종 모두 재고 없음). `apply` 시작 102초 뒤 `ssh.direct` 가 생겼고, 이 머신의 `~/.ssh/id_ed25519` 로 첫 로그인이 됐다. `nvidia-smi` 는 드라이버 595.112.07 의 RTX 4090 을 보여줬고, torch 2.9.1+cu128 로 CUDA 행렬곱이 돌았다. 이 구성은 키를 보내지 않는다. 컨테이너 PID 1 에 `PUBLIC_KEY` 가 있었고 `authorized_keys` 에 키가 두 개 있었으므로, 계정의 키가 Pod 에 들어간다. 2026-11-24 의 '키가 등록돼 있지 않다'는 기록은 틀렸다. `destroy` 로 Pod 을 지웠고, 전체 109초, 약 USD 0.03.

이 페이지의 나머지는 프로바이더 1.0.8 에 관한 것이며, 10월 실행 기록으로 남겨 둡니다.

### 프로바이더 2.2.0 (2026-12-14)

2.1.0 (2026-12-10) 과 2.2.0 (2026-12-11) 은 `runpod/terraform-provider-runpod` 의 GitHub 릴리스로 나왔지만, 2026-12-14 Terraform Registry 의 최신은 여전히 2.0.0 이라 `= 2.2.0` 으로 `init -upgrade` 하면 실패합니다. 실습은 `= 2.0.0` 을 유지합니다. 실행은 2.2.0 릴리스의 `darwin_arm64` zip (`SHA256SUMS` 와 체크섬 일치) 을 CLI 설정의 `filesystem_mirror` 로 썼고, Terraform 1.17.2, GraphQL 권한 없는 실습 키 ([#200](https://github.com/litkhai/notes-on-runpod/issues/200)). 기록: [`provider_2.2.0_2026-12-14.json`](https://github.com/litkhai/notes-on-runpod/blob/main/terraform/results/provider_2.2.0_2026-12-14.json).

| 단계 | 결과 |
|---|---|
| 2.0.0 설정을 2.2.0 으로 plan | `02-pod`, `01-endpoint` 모두 종료 코드 0, 변경 없음 |
| 기존 Pod (2.0.0 으로 생성) 이름 변경 | 2.6초에 적용됐지만 plan 에 `env` 변경도 있었고 **컨테이너가 재시작됐습니다**: PID 1 이 21초였다가 약 25초 뒤 23초, SSH 주소도 바뀜. 변경 기록은 이름 변경이 더 이상 재시작하지 않는다고 합니다 |
| 2.2.0 으로 만든 Pod 이름 변경 (2026-12-24, [#208](https://github.com/litkhai/notes-on-runpod/issues/208)) | **역시 재시작됐습니다.** 설정값 중 바뀐 것은 `name` 뿐이었습니다. PID 1 이 84초였다가 31초 뒤 24초였고, `/root` 에 쓴 파일이 사라졌으며 SSH 주소도 바뀌었습니다. 2.2.0 소스를 보면 이름 변경 때 `image` 와 바뀌지 않은 `env` 는 빼지만 `disk`, `ports`, `mounts` 는 여전히 보냅니다. 이 중 무엇이 재시작을 일으키는지는 가려내지 않았습니다 |
| 그 Pod 에 `wait_for_ready = true` 추가 | 제자리 변경, 재시작 없음 (PID 1 26초 → 44초) |
| `wait_for_ready = true` 로 새 Pod | `apply` 110.9초 (없을 때 2.1초), 3초 뒤 SSH 와 `nvidia-smi` 응답 |
| 2.2.0 의 `01-endpoint` | `/runsync` 한 번: 32.4초에 `Hello, Terraform!` (콜드 스타트). `destroy` 5.8초 |
| 모든 plan 의 경고 | "GraphQL shim" 의 `API returned status 401`: 프로바이더가 폐기 예정인 `machine_id`, `volume_encrypted` (Pod) 와 `users` (엔드포인트) 를 GraphQL 로 읽고, GraphQL 권한 없는 키에서는 null 로 둡니다. 2.0.0 과 같은 경고이며 오류가 아닙니다 |

**`wait_for_ready` 뒤의 JupyterLab, 2026-12-24** ([#208](https://github.com/litkhai/notes-on-runpod/issues/208)). RTX 2000 Ada 에서 `apply` 는 77.3초 걸렸습니다. 브라우저나 curl User-Agent 로는 `apply` 가 끝난 지 3초 안에 `/api` 가 200 이었고, `/` 는 10초 안에 404 에서 `/lab` 리다이렉트로 바뀌었습니다. Python 기본 User-Agent 는 같은 Pod 에 같은 시각에 보냈는데도 확인한 65초 내내 403 (Cloudflare "Access denied") 이었습니다. 2026-12-14 의 5분간 403 은 이 때문입니다. 스크립트로 프록시를 부를 때는 User-Agent 를 지정하세요. 노트북 화면을 브라우저로 열어 보지는 않았습니다. Pod 는 시간당 $0.24 로 5분 미만 돌았고 약 USD 0.02 입니다. 기록: [`provider_2.2.0_2026-12-24.json`](https://github.com/litkhai/notes-on-runpod/blob/main/terraform/results/provider_2.2.0_2026-12-24.json).

### 먼저 읽을 것 — 두 가지 차단 이슈

<div class="danger" markdown="1">
**1. Terraform 1.5.x 에서는 이 프로바이더를 설치할 수 없습니다.**

```
error decoding signing key: openpgp: invalid data: armor invalid
```

**Terraform 1.6 이상**이 필요하며 1.15.8 에서 확인했습니다. Homebrew 의 `terraform` 포뮬러는 BUSL 라이선스 변경 이후 1.5.7 에 멈춰 있어 `brew install terraform` 으로는 동작하지 않는 버전이 설치됩니다. `brew install hashicorp/tap/terraform` 을 사용하세요.
</div>

<div class="danger" markdown="1">
**2. 프로바이더 v1.0.9 는 배포돼 있지만 사용할 수 없습니다.**

`endpoint_jobs` 와 `endpoint_workers` 데이터소스의 속성에 `Required`, `Optional`, `Computed` 가 모두 설정돼 있지 않아 Terraform 이 프로바이더 스키마 자체를 로드하지 못합니다. `validate`, `plan`, `apply` 를 포함한 모든 명령이 실패합니다.

```
Error converting data source schema: The schema for the data source
"runpod_endpoint_workers" couldn't be converted into a usable type.
AttributeName("workers"): must have Required, Optional, or Computed set..
```

이 실습들은 **정확히** `= 1.0.8` 로 고정합니다. `~> 1.0.8` 같은 범위 지정은 조용히 1.0.9 로 해석되어 깨집니다.
</div>

### 1.0.8 과 1.0.9 의 스키마 차이

프로바이더 공식 예제는 1.0.9 기준이라 1.0.8 에서는 동작하지 않습니다.

| | v1.0.8 (여기서 사용) | v1.0.9 (깨짐) |
|---|---|---|
| `runpod_endpoint` 의 이미지 지정 | `template_id` → `runpod_template` 경유 | `image_name` 직접 지정 |
| GPU 선택 | `gpu_type_ids` (목록, 우선순위 순) | `gpu_type_id` (단일 문자열) |

1.0.8 에서 엔드포인트는 리소스 두 개로 구성됩니다. 이미지를 담은 템플릿을 먼저 등록하고 엔드포인트가 그것을 가리킵니다. 실제로는 이 쪽이 콘솔의 흐름을 더 충실히 반영하며, 하나의 템플릿으로 여러 엔드포인트를 만들 수 있습니다.

또한 공식 `examples/network_volume/main.tf` 는 `runpod_network_volume` 에 `type = ...` 을 설정하지만 1.0.8 에는 그런 속성이 없습니다(`storage_tier` 가 있음). 공식 예제는 동작하는 코드가 아니라 스케치로 취급하세요.

### 실제 API 로 검증한 항목

실제 키로 읽기 전용 호출과 `terraform plan` 만 실행한 항목 — 생성한 것 없음, 과금 없음:

| 확인 항목 | 결과 |
|---|---|
| 1.15.8 에서 `terraform init` | 프로바이더 `= 1.0.8` 정상 설치 |
| `terraform validate`, 두 실습 모두 | Success |
| `01-endpoint` 의 `terraform plan` | `Plan: 2 to add, 0 to change, 0 to destroy` |
| `gpu_type_ids` 기본값 | 둘 다 실제 카탈로그(48종)에 존재 |
| `data_center_id` 기본값 (당시 `US-KS-2`) | `US-KS-2` 는 49개 중 실재, `global_network = true`; 현재 `EU-RO-1`, 아래 참조 |

"2 to add" 까지 도달했다는 것이 핵심입니다. 프로바이더 인증이 되고, 스키마가 맞고, 거부되는 항목이 없다는 뜻입니다. 리소스를 만드는 것은 `apply` 뿐입니다.

**`01-endpoint` 의 `apply` 와 `destroy`, 2026-10-11** (Terraform 1.16.4, 프로바이더 1.0.8): 두 리소스가 생성됐고, 직후의 `plan` 은 변경 없음, `destroy` 후 계정에 남은 것이 없었습니다. 우회 두 가지가 필요했습니다:

| 일어난 일 | `main.tf` 의 수정 |
|---|---|
| `runpod_template` 에서 `Provider produced inconsistent result after apply` — `.readme`, `.container_registry_auth_id`, `.ports` 가 채워져 돌아옴. 템플릿은 tainted 로 남음 | `readme = ""`, `container_registry_auth_id = ""`, `ports = ["8888/http", "22/tcp"]` (`[]` 는 유지되지 않음) |
| `runpod_endpoint` 에서 `.network_volume_id` 로 같은 오류 | `network_volume_id = ""` |

이미지는 템플릿이 스스로 pull 할 수 있어야 합니다. 콘솔이 빌드한 `registry.runpod.net` 이미지는 `Failed to get Hub registry auth` 로 실패합니다.

**`01-endpoint` 의 요청 처리, 2026-10-20** (같은 Terraform·프로바이더, Lab 01 을 `--platform linux/amd64` 로 빌드해 Docker Hub 에 푸시한 `docker.io/litkhai/hello-worker:v1.0.0`): `apply` 가 두 리소스를 각각 1초 만에 만들었습니다. `{"input": {"name": "Terraform"}}` 로 `/run` 한 건을 보내 `COMPLETED` 와 `{"greeting": "Hello, Terraform!"}` 를 받았고, `delayTime` 6,280 ms, `executionTime` 57 ms, GPU 는 `gpu_type_ids` 의 첫 항목인 RTX 4090 이었습니다. 워커 로그에는 digest 기준 pull, SDK 1.12.0 fitness check 일곱 개 통과, 그 작업의 `Started.` 와 `Finished.` 가 남았습니다. `destroy` 가 둘 다 지웠고, `hol-hello-worker` 템플릿·엔드포인트는 남지 않았으며 `currentSpendPerHr` 는 0 이었습니다.

**`02-pod` 의 `apply` 와 `destroy`, 2026-10-16** (Terraform 1.16.4, 프로바이더 1.0.8, 이미지 `runpod/pytorch:1.0.7-cu1281-torch291-ubuntu2404`): 세 번 실행했고 모두 삭제했으며, 계정에는 Pod·네트워크 볼륨이 남지 않았고 `currentSpendPerHr` 는 0 이었습니다.

| 실행 | 결과 |
|---|---|
| 네트워크 볼륨 없이 | 2 초 만에 `Apply complete`; 약 3 분 뒤 SSH 포트 공개; `ssh root@<ip> -p <port>` 접속, `nvidia-smi` 와 `torch.cuda.is_available()` True; `destroy` 정상 |
| `EU-RO-1` 에 20 GB 네트워크 볼륨과 함께 | 볼륨과 Pod 생성; Pod 이 `EU-RO-1` 에 배치되고 볼륨이 `/workspace` 에 마운트됨(네트워크 파일시스템), 파일 쓰기·읽기 확인; `destroy` 가 둘 다 삭제 |
| `lifecycle { ignore_changes = [machine_id] }` 추가 | `apply` 직후 `plan` 에 리소스 변경 없음, 출력값만 변경 |

드러난 것:

| 발견 | 영향 |
|---|---|
| **`gpu_type_id` 가 전송되지 않습니다.** 프로바이더의 생성 요청에 GPU 필드가 없어 Runpod 이 가용성 기준으로 고릅니다(`gpuTypePriority` 기본값 `availability`) | RTX A4500(시간당 $0.25)을 지정했지만 모든 Pod 이 시간당 $0.89 인 RTX 4090 으로 떴고, state 에는 A4500 으로 남았습니다. `apply` 후 `cost_per_hr` 를 확인하세요 |
| **`machine_id` 가 drift 합니다.** Read 가 Pod 이 배치된 머신을 저장하는데, 이 속성은 Optional 이고 Computed 가 아닙니다 | 위의 `ignore_changes` 가 없으면 `apply` 이후 모든 `plan` 이 in-place update 를 제안합니다 |
| **`start_ssh` / `start_jupyter` 도 전송되지 않습니다** | 이미지가 기본으로 22 번 포트를 열어 SSH 는 동작했습니다. Jupyter 는 확인하지 않았습니다 |
| **볼륨의 데이터센터가 스토리지를 지원해야 합니다.** 이전 기본값 `US-KS-2` 는 `storageSupport = false` 였습니다 | 기본값을 `EU-RO-1` 로 바꿨습니다. apply 전에 `dataCenters { id storageSupport }` 를 확인하세요 |

**Jupyter: 2026-11-26 확인** ([#161](https://github.com/litkhai/notes-on-runpod/issues/161)). 이제 `start_jupyter` (기본값 `true`) 를 보내는 프로바이더 2.0.0 으로, EU-RO-1 의 RTX 2000 Ada (시간당 $0.24, 재고가 있던 첫 GPU) 에서 `apply` 126초 뒤 8888 프록시가 *Jupyter Server* 로그인 페이지를 돌려줬다. Pod 조회의 `ports` 는 `8888/http`, `22/tcp`. `destroy` 정상, 전체 133초, 약 USD 0.01.

<div class="note" markdown="1">
GPU 나 데이터센터 ID 를 추측하지 마세요. `data "runpod_data_centers"` 와 `data "runpod_gpu_types"` 로 읽으면 됩니다. 데이터소스만 있는 설정은 `apply` 해도 생성되는 것이 없습니다.
</div>

### 첫 apply 에서 얻은 교훈

2026-10-11 `01-endpoint` 에서 `apply` → 요청 → `destroy` 를 실행하며 얻은 것:

| 교훈 | 근거 |
|---|---|
| **`plan` 이 통과해도 `apply` 가 통과한다는 보장은 없습니다.** `plan` 은 설정을 스키마와 대조할 뿐이고, API 가 돌려주는 값은 `apply` 에서야 보입니다 | `plan` 은 `2 to add` 였지만 `apply` 는 API 가 채운 값 때문에 두 번 실패했다 |
| **실패한 `apply` 도 실제 리소스를 만들 수 있습니다.** 오류 뒤에는 종료 코드만 보지 말고 `terraform state list` 와 계정을 확인하세요 | 템플릿이 계정에 생성됐고 state 에 `tainted` 로 남았다. 다음 `apply` 가 교체했고 `destroy` 가 지웠다 |
| **Optional 이면서 Computed 가 아닌 속성을 apply 전에 찾으세요.** `terraform providers schema -json` 으로 볼 수 있고, API 가 채우는 속성이면 API 가 돌려주는 값으로 명시합니다 | `readme`, `container_registry_auth_id`, `ports`, `network_volume_id` |
| **`apply` 직후 drift 를 확인하세요.** `terraform plan -detailed-exitcode` 가 0 이면 설정과 실제 상태가 일치합니다 | 수정 후 0 을 반환했다 |
| **`destroy` 후 계정이 비었는지 확인하세요.** 템플릿·엔드포인트 목록과 `myself { currentSpendPerHr }` 를 봅니다 | `hol-*` 템플릿 없음, 추가 엔드포인트 없음, 비용 0 |
| **템플릿이 스스로 pull 할 수 있는 이미지를 쓰세요.** 콘솔 GitHub 빌드는 `registry.runpod.net` 에 올라가며, 이 레지스트리는 콘솔이 만든 템플릿에만 이미지를 내줍니다 | 모든 워커에서 `Failed to get Hub registry auth` |

### 인증

프로바이더가 환경변수 `RUNPOD_API_KEY` 를 직접 읽으므로 어떤 `.tf` 나 `.tfvars` 파일에도 키가 들어가지 않습니다. 프로바이더 블록은 의도적으로 비어 있습니다.

```hcl
provider "runpod" {}
```

### 작업 흐름

```bash
cd terraform/01-endpoint
cp terraform.tfvars.example terraform.tfvars   # image_name 설정
set -a; . ../../.env; set +a

terraform init
terraform plan       # apply 전에 반드시 읽을 것
terraform apply
terraform output test_command

terraform destroy    # 끝나면
```

### State 파일

`terraform.tfstate` 에는 프로바이더가 반환한 모든 값이 평문으로 기록됩니다. 저장소 `.gitignore` 는 `*.tfstate*`, `*.tfvars`, `.terraform/` 을 제외하고 `.terraform.lock.hcl` 은 의도적으로 남깁니다. 프로바이더 해시를 고정하므로 버전 관리 대상이 맞습니다.

<div class="warn" markdown="1">
가상의 우려가 아닙니다. Runpod 공식 프로바이더 레포에는 `examples/pytorch/terraform.tfstate` 가 커밋돼 있습니다. 이 습관은 따라하지 마세요.
</div>

[저장소에서 전체 트랙 보기 →](https://github.com/litkhai/notes-on-runpod/tree/main/terraform)

</div>

<div class="lang" data-lang="zh" markdown="1">

## 简体中文

把 Serverless 和 Pod 路线在控制台中手动完成的所有操作，改为以声明式方式完成。

| 实验 | 创建的资源 | 空闲时的费用 |
|---|---|---|
| [01-endpoint](https://github.com/litkhai/notes-on-runpod/tree/main/terraform/01-endpoint) | `runpod_template` + `runpod_serverless_endpoint` | **无**——`workers_min = 0` |
| [02-pod](https://github.com/litkhai/notes-on-runpod/tree/main/terraform/02-pod) | `runpod_pod`（+ 可选的 `runpod_network_volume`） | **按分钟计费** |

### Provider 2.0.0（REST v2）

Provider 1.0.8 调用的是 REST v1，Runpod 已于 2026-11-15 停用。两个实验现在固定为 `= 2.0.0`（2026-10-27），这是基于 REST v2 的重写版本，不接受 1.x 配置（[#115](https://github.com/litkhai/notes-on-runpod/issues/115)）。Endpoint 资源是 `runpod_serverless_endpoint`，接受 GPU *池*（`gpu_pools = ["ADA_24", "AMPERE_16"]`），`endpoint_type`、`scaling_type` 和 `scaling_value` 为必填。Pod 接受 `image`、`disk`、`cloud`，卷以 `persistent_volume = { size, path }` 或 `network_volumes = [{ volume_id, path }]` 给出。

2026-11-24 使用 Terraform 1.17.2 和 scoped 实验密钥（GraphQL 为 None）运行：

| 运行 | 结果 |
|---|---|
| `01-endpoint` apply | 创建了模板和 endpoint；一次 `/run` 在 RTX 4090 上返回 `Hello, Terraform 2.0.0!`（冷启动 25.4 秒，执行 155 ms）；apply 后的 `plan`：无变更；`destroy` 删除了两者 |
| `02-pod`，Pod volume | 得到所请求的 RTX 2000 Ada（每小时 USD 0.24），`/workspace` 为 20 GB Pod volume；JupyterLab 在代理 URL 上响应；`plan`：无变更；5 分钟后删除 |
| `02-pod`，network volume | 在 EU-RO-1 创建 20 GB 卷和 Pod，卷挂在 `/workspace`；`plan`：无变更；两者都已删除 |

与下文 1.0.8 记录相比的变化：

- **不再需要 1.0.8 的变通方法。** 没有为规避 "inconsistent result after apply" 而设的 `readme = ""`、`ports`、`network_volume_id = ""`，也没有 `ignore_changes = [machine_id]`——每次 apply 后的 `plan` 都显示无变更。
- **`gpu_type_id` 会被发送。** 1.0.8 丢掉了它，Pod 变成 RTX 4090；2.0.0 给出了所请求的 RTX 2000 Ada。
- **没有 GraphQL 权限的密钥也能用。** Provider 仍通过 GraphQL 读取少数已弃用属性（`machine_id`、`volume_encrypted`、模板 `readme`、endpoint `users`）。GraphQL 为 None 时该读取返回 401，provider 只给出警告并将这些属性置为 null。
- **旧的模板名可能被拒绝。** 第一次 `apply` 创建了模板，随后 endpoint 因 `400 endpoint template names must be unique` 失败。直接调用 REST 也一样；换新名字即可。`template_name` 的默认值已改为 `hol-hello-worker-v2`。
- **SSH：`ssh.direct` 过了四分多钟才出现**（EUR-IS-1）。sshd 有响应；当时认为本机的密钥未在账号中注册，因此没有尝试登录。这一判断有误：2026-11-26 账号的密钥进入了 Pod，登录成功（[#156](https://github.com/litkhai/notes-on-runpod/issues/156)）。

**自 2026-11-26 起默认镜像为 `runpod/pytorch:2.2.0-cu1281-torch291-ubuntu2404`**（[#143](https://github.com/litkhai/notes-on-runpod/issues/143)），此前为 1.0.7。CUDA 12.8 和 torch 2.9.1 不变。`terraform validate` 通过，未重新执行 `apply`。镜像本身在 REST v2 GPU Pod（L4，Secure）上检查过：SSH、`torch.cuda.is_available()` 与一次 CUDA 矩阵乘法，以及用 `startJupyter` 创建后 126 秒 8888 代理上的 JupyterLab。

**`apply` 后 SSH 登录，2026-11-26**（[#156](https://github.com/litkhai/notes-on-runpod/issues/156)）。EU-RO-1 的 RTX 4090，$0.89/hr，默认镜像 2.2.0（18 秒前的尝试中 4 种 GPU 都没有容量）。`apply` 开始 102 秒后出现 `ssh.direct`，用本机的 `~/.ssh/id_ed25519` 第一次就登录成功：`nvidia-smi` 显示 RTX 4090，驱动 595.112.07，torch 2.9.1+cu128 跑通了 CUDA 矩阵乘。此配置不发送任何密钥；容器 PID 1 上设有 `PUBLIC_KEY`，`authorized_keys` 中有两把密钥，说明账号的密钥会进入 Pod。2026-11-24 所记“密钥未注册”有误。`destroy` 删除了 Pod；全程 109 秒，约 USD 0.03。

本页其余部分描述的是 provider 1.0.8，作为 10 月运行的记录保留。

### Provider 2.2.0（2026-12-14）

2.1.0（2026-12-10）和 2.2.0（2026-12-11）已作为 `runpod/terraform-provider-runpod` 的 GitHub release 发布，但 2026-12-14 时 Terraform Registry 上最新的仍是 2.0.0，因此用 `= 2.2.0` 执行 `init -upgrade` 会失败。实验继续固定 `= 2.0.0`。本次运行通过 CLI 配置中的 `filesystem_mirror` 使用 2.2.0 release 的 `darwin_arm64` zip（校验和与 `SHA256SUMS` 一致），Terraform 1.17.2，无 GraphQL 权限的实验密钥（[#200](https://github.com/litkhai/notes-on-runpod/issues/200)）。记录：[`provider_2.2.0_2026-12-14.json`](https://github.com/litkhai/notes-on-runpod/blob/main/terraform/results/provider_2.2.0_2026-12-14.json)。

| 步骤 | 结果 |
|---|---|
| 用 2.2.0 plan 2.0.0 配置 | `02-pod` 和 `01-endpoint`：退出码 0，无变更 |
| 重命名已有 Pod（由 2.0.0 创建） | 2.6 秒完成，但 plan 中 `env` 也有变化，**容器重启了**：PID 1 运行 21 秒，约 25 秒后变成 23 秒，SSH 地址也变了。变更日志说重命名不再重启 |
| 重命名由 2.2.0 创建的 Pod（2026-12-24，[#208](https://github.com/litkhai/notes-on-runpod/issues/208)） | **同样重启了。** 配置值中只有 `name` 变化。PID 1 之前运行 84 秒，31 秒后为 24 秒，写在 `/root` 的文件消失，SSH 地址也变了。按 2.2.0 源码，重命名不发送 `image` 和未变化的 `env`，但仍发送 `disk`、`ports` 和 `mounts`；未查明是其中哪一项导致重启 |
| 给该 Pod 加上 `wait_for_ready = true` | 原地更新，没有重启（PID 1 26 秒 → 44 秒） |
| 用 `wait_for_ready = true` 新建 Pod | `apply` 用时 110.9 秒（不加时 2.1 秒），3 秒后 SSH 和 `nvidia-smi` 可用 |
| 2.2.0 上的 `01-endpoint` | 一次 `/runsync`：32.4 秒返回 `Hello, Terraform!`（冷启动）；`destroy` 5.8 秒 |
| 每次 plan 的警告 | 来自 "GraphQL shim" 的 `API returned status 401`：provider 通过 GraphQL 读取已弃用的 `machine_id`、`volume_encrypted`（Pod）和 `users`（endpoint），密钥无 GraphQL 权限时置为 null。与 2.0.0 相同，不是错误 |

**`wait_for_ready` 之后的 JupyterLab，2026-12-24**（[#208](https://github.com/litkhai/notes-on-runpod/issues/208)）。在 RTX 2000 Ada 上 `apply` 用时 77.3 秒。使用浏览器或 curl 的 User-Agent 时，`apply` 返回后 3 秒内 `/api` 返回 200，`/` 在 10 秒内从 404 变为重定向到 `/lab`。Python 默认 User-Agent 在同一 Pod、同一时间的 65 秒探测中始终是 403（Cloudflare "Access denied"）。这解释了 2026-12-14 的 5 分钟 403：用脚本访问代理时请设置 User-Agent。没有在浏览器中打开笔记本界面。Pod 以 $0.24/hr 运行不到 5 分钟，约 USD 0.02。记录：[`provider_2.2.0_2026-12-24.json`](https://github.com/litkhai/notes-on-runpod/blob/main/terraform/results/provider_2.2.0_2026-12-24.json)。

### 请先阅读——两个阻断性问题

<div class="danger" markdown="1">
**1. Terraform 1.5.x 无法安装这个 provider。**

```
error decoding signing key: openpgp: invalid data: armor invalid
```

需要 **Terraform 1.6+**；已在 1.15.8 上验证。BUSL 许可证变更之后，Homebrew 的 `terraform` formula 被冻结在 1.5.7，所以 `brew install terraform` 安装的版本无法使用。请使用 `brew install hashicorp/tap/terraform`。
</div>

<div class="danger" markdown="1">
**2. Provider v1.0.9 已发布但无法使用。**

它的 `endpoint_jobs` 和 `endpoint_workers` data source 声明了一个 `Required`、`Optional`、`Computed` 都没有设置的属性，因此 Terraform 根本无法加载 provider schema。所有命令都会失败——`validate`、`plan` 和 `apply` 无一例外：

```
Error converting data source schema: The schema for the data source
"runpod_endpoint_workers" couldn't be converted into a usable type.
AttributeName("workers"): must have Required, Optional, or Computed set..
```

这些实验**精确**固定为 `= 1.0.8`。像 `~> 1.0.8` 这样的范围会悄无声息地解析为 1.0.9 并导致失败。
</div>

### 1.0.8 与 1.0.9 的 schema 差异

provider 自带的示例针对的是 1.0.9，在 1.0.8 上无法运行：

| | v1.0.8（本文使用） | v1.0.9（已损坏） |
|---|---|---|
| `runpod_endpoint` 的镜像 | 通过 `template_id` → `runpod_template` | 直接使用 `image_name` |
| GPU 选择 | `gpu_type_ids`（列表，按优先级排序） | `gpu_type_id`（单个字符串） |

在 1.0.8 上，一个 endpoint 由两个资源组成——先注册一个包含镜像的 template，再让 endpoint 指向它。这更忠实地反映了控制台的结构，而且一个 template 可以支撑多个 endpoint。

另外，上游的 `examples/network_volume/main.tf` 在 `runpod_network_volume` 上设置了 `type = ...`，但 1.0.8 中并不存在这个属性（它有的是 `storage_tier`）。请把上游示例当作草图，而不是可运行的代码。

### 针对真实 API 的验证

使用真实密钥进行只读调用和 `terraform plan`——没有创建任何资源，也没有产生任何费用：

| 检查项 | 结果 |
|---|---|
| 在 1.15.8 上执行 `terraform init` | Provider `= 1.0.8` 顺利安装 |
| 两个实验的 `terraform validate` | 成功 |
| 在 `01-endpoint` 上执行 `terraform plan` | `Plan: 2 to add, 0 to change, 0 to destroy` |
| `gpu_type_ids` 的默认值 | 两者都出现在包含 48 种 GPU 类型的实时目录中 |
| `data_center_id` 默认值（当时为 `US-KS-2`） | `US-KS-2` 存在于 49 个之中，`global_network = true`；现在为 `EU-RO-1`，见下文 |

走到 "2 to add" 才是有意义的部分：provider 完成认证、schema 匹配，并且没有任何内容被拒绝。只有 `apply` 才会创建资源。

**2026-10-11 在 `01-endpoint` 上执行 `apply` 和 `destroy`**（Terraform 1.16.4，provider 1.0.8）：两个资源都已创建，紧接着的 `plan` 显示没有变更，`destroy` 之后账号被清空。这需要两个变通办法：

| 发生了什么 | `main.tf` 中的修复 |
|---|---|
| `runpod_template` 上出现 `Provider produced inconsistent result after apply`——`.readme`、`.container_registry_auth_id`、`.ports` 返回时被填入了值；template 被标记为 tainted | `readme = ""`、`container_registry_auth_id = ""`、`ports = ["8888/http", "22/tcp"]`（`[]` 不会被保留） |
| `runpod_endpoint` 的 `.network_volume_id` 出现同样的问题 | `network_volume_id = ""` |

镜像必须是 template 能够自行拉取的：在控制台构建的 `registry.runpod.net` 镜像会以 `Failed to get Hub registry auth` 失败。

**2026-10-20 在 `01-endpoint` 上处理请求**（相同的 Terraform 和 provider，镜像 `docker.io/litkhai/hello-worker:v1.0.0`，由 Lab 01 以 `--platform linux/amd64` 构建并推送到 Docker Hub）：`apply` 创建两个资源各用时 1 s。一次带 `{"input": {"name": "Terraform"}}` 的 `/run` 返回 `COMPLETED` 以及 `{"greeting": "Hello, Terraform!"}`，`delayTime` 6,280 ms，`executionTime` 57 ms，运行在 RTX 4090 上——即 `gpu_type_ids` 中的第一项。worker 日志显示按 digest 拉取、SDK 1.12.0 的全部七项 fitness 检查通过，随后是该 job 的 `Started.` 和 `Finished.`。`destroy` 删除了两者；不再有名为 `hol-hello-worker` 的 template 或 endpoint，`currentSpendPerHr` 为 0。

**2026-10-16 在 `02-pod` 上执行 `apply` 和 `destroy`**（Terraform 1.16.4，provider 1.0.8，镜像 `runpod/pytorch:1.0.7-cu1281-torch291-ubuntu2404`）：共运行三次，全部已销毁，账号中没有留下 Pod，没有 network volume，`currentSpendPerHr` 为 0。

| 运行 | 结果 |
|---|---|
| 不带 network volume | 2 s 内 `Apply complete`；约 3 分钟后 SSH 端口公开；`ssh root@<ip> -p <port>` 可用，`nvidia-smi` 正常，`torch.cuda.is_available()` 为 True；`destroy` 干净 |
| 带 `EU-RO-1` 中 20 GB 的 network volume | volume 和 Pod 均已创建；Pod 落在 `EU-RO-1`，volume 挂载于 `/workspace`（网络文件系统），写入文件并成功读回；`destroy` 删除了两者 |
| 带 `lifecycle { ignore_changes = [machine_id] }` | `apply` 之后紧接着的 `plan` 没有显示资源变更，只有 output 值 |

它揭示了：

| 发现 | 后果 |
|---|---|
| **`gpu_type_id` 不会被发送。** provider 的创建请求中不带任何 GPU 字段，所以 Runpod 按可用性挑选（`gpuTypePriority` 默认为 `availability`） | 请求的是 RTX A4500（$0.25/hr）；每个 Pod 实际都是 RTX 4090，$0.89/hr，而 state 中仍写着 A4500。`apply` 之后请读取 `cost_per_hr` |
| **`machine_id` 会漂移。** Read 会记录 Pod 落在的机器；该属性是 Optional 而非 Computed | 如果没有上面的 `ignore_changes`，`apply` 之后的每次 `plan` 都会提议一次原地更新 |
| **`start_ssh` / `start_jupyter` 也不会被发送** | SSH 照样能用——镜像默认暴露 22 端口。Jupyter 未检查 |
| **volume 所在的数据中心必须支持存储。** 之前的默认值 `US-KS-2` 报告 `storageSupport = false` | 默认值已改为 `EU-RO-1`。apply 之前请检查 `dataCenters { id storageSupport }` |

**Jupyter：2026-11-26 已验证**（[#161](https://github.com/litkhai/notes-on-runpod/issues/161)）。provider 2.0.0 现在会发送 `start_jupyter`（默认 `true`）：EU-RO-1 的 RTX 2000 Ada，$0.24/hr（第一个有库存的 GPU），`apply` 后 126 秒 8888 代理返回 *Jupyter Server* 登录页，Pod 读取到的 `ports` 为 `8888/http`、`22/tcp`；`destroy` 干净，全程 133 秒，约 USD 0.01。

<div class="note" markdown="1">
不要猜测 GPU 或数据中心的 ID。请从 `data "runpod_data_centers"` 和 `data "runpod_gpu_types"` 中读取——只包含 data source 的配置在 `apply` 时不会创建任何东西。
</div>

### 第一次 apply 的教训

来自 2026-10-11 在 `01-endpoint` 上执行 `apply` → 请求 → `destroy` 的过程：

| 教训 | 依据 |
|---|---|
| **`plan` 通过不代表 `apply` 会成功。** `plan` 只依据 schema 校验配置；只有 `apply` 才能看到 API 返回的内容 | `plan` 显示 `2 to add`；随后 `apply` 因 API 填入的值失败了两次 |
| **失败的 `apply` 仍可能创建真实资源。** 出错后请检查 `terraform state list` 和账号，而不只是看退出码 | template 存在于账号中，并在 state 中处于 `tainted` 状态；下一次 `apply` 替换了它，`destroy` 删除了它 |
| **在 apply 之前找出 Optional 但非 Computed 的属性。** `terraform providers schema -json` 会列出它们；如果 API 会填入其中某个属性，就显式设置为 API 返回的值 | `readme`、`container_registry_auth_id`、`ports`、`network_volume_id` |
| **`apply` 之后立即检查漂移。** 当配置与实际状态一致时，`terraform plan -detailed-exitcode` 返回 0 | 修复之后返回 0 |
| **`destroy` 之后确认账号已清空。** 列出 template 和 endpoint，并读取 `myself { currentSpendPerHr }` | 没有 `hol-*` template，没有多余的 endpoint，支出为 0 |
| **使用 template 能自行拉取的镜像。** 控制台的 GitHub 构建产物位于 `registry.runpod.net`，它只为控制台创建的 template 提供服务 | 每个 worker 上都出现 `Failed to get Hub registry auth` |

### 认证

provider 从环境变量中读取 `RUNPOD_API_KEY`，所以任何 `.tf` 或 `.tfvars` 文件中都不放密钥。provider 块是刻意留空的：

```hcl
provider "runpod" {}
```

### 工作流程

```bash
cd terraform/01-endpoint
cp terraform.tfvars.example terraform.tfvars   # set your image_name
set -a; . ../../.env; set +a

terraform init
terraform plan       # always read this before applying
terraform apply
terraform output test_command

terraform destroy    # when finished
```

### State 文件

`terraform.tfstate` 以明文记录 provider 返回的一切。仓库的 `.gitignore` 覆盖了 `*.tfstate*`、`*.tfvars` 和 `.terraform/`，同时刻意保留 `.terraform.lock.hcl`——它固定了 provider 的哈希，应当纳入版本控制。

<div class="warn" markdown="1">
这并非假设性的担忧：Runpod 官方 provider 仓库中就提交了 `examples/pytorch/terraform.tfstate`。不要沿袭这种习惯。
</div>

[仓库中的完整路线 →](https://github.com/litkhai/notes-on-runpod/tree/main/terraform)

</div>

<div class="lang" data-lang="ja" markdown="1">

## 日本語

Serverless と Pod のトラックでコンソールから手作業で行うことを、すべて宣言的に行います。

| ラボ | 作成するもの | アイドル時のコスト |
|---|---|---|
| [01-endpoint](https://github.com/litkhai/notes-on-runpod/tree/main/terraform/01-endpoint) | `runpod_template` + `runpod_serverless_endpoint` | **なし**（`workers_min = 0`） |
| [02-pod](https://github.com/litkhai/notes-on-runpod/tree/main/terraform/02-pod) | `runpod_pod`（+ 任意で `runpod_network_volume`） | **分単位で課金** |

### プロバイダー 2.0.0（REST v2）

プロバイダー 1.0.8 は REST v1 を呼んでいましたが、Runpod は 2026-11-15 に廃止しました。両方のラボは、REST v2 ベースで作り直された `= 2.0.0`（2026-10-27）に固定しています。このバージョンは 1.x の構成を受け付けません（[#115](https://github.com/litkhai/notes-on-runpod/issues/115)）。endpoint のリソースは `runpod_serverless_endpoint` で、GPU の*プール*（`gpu_pools = ["ADA_24", "AMPERE_16"]`）を受け取り、`endpoint_type`、`scaling_type`、`scaling_value` が必須です。Pod は `image`、`disk`、`cloud` を受け取り、ボリュームは `persistent_volume = { size, path }` か `network_volumes = [{ volume_id, path }]` で指定します。

2026-11-24 に Terraform 1.17.2 と scoped なラボ用キー（GraphQL None）で実行しました。

| 実行 | 結果 |
|---|---|
| `01-endpoint` の apply | テンプレートと endpoint を作成。`/run` 1 回が RTX 4090 で `Hello, Terraform 2.0.0!` を返した（コールドスタート 25.4 秒、実行 155 ms）。apply 直後の `plan`：変更なし。`destroy` で両方削除 |
| `02-pod`、Pod volume | 指定どおり RTX 2000 Ada（1 時間 USD 0.24）、`/workspace` は 20 GB の Pod volume。JupyterLab がプロキシ URL で応答。`plan`：変更なし。5 分後に削除 |
| `02-pod`、network volume | EU-RO-1 に 20 GB のボリュームと Pod、ボリュームは `/workspace`。`plan`：変更なし。両方削除 |

下の 1.0.8 の記録から変わったこと：

- **1.0.8 の回避策は不要です。** "inconsistent result after apply" を避けるための `readme = ""`、`ports`、`network_volume_id = ""` も、`ignore_changes = [machine_id]` もなしで、毎回 apply 直後の `plan` は変更なしでした。
- **`gpu_type_id` が送られます。** 1.0.8 はこの値を落とし Pod が RTX 4090 になりましたが、2.0.0 は指定した RTX 2000 Ada を割り当てました。
- **GraphQL の権限がないキーでも動きます。** プロバイダーはまだ一部の非推奨属性（`machine_id`、`volume_encrypted`、テンプレートの `readme`、endpoint の `users`）を GraphQL から読みます。GraphQL None ではその読み取りが 401 になり、プロバイダーは警告を出して該当属性を null にしました。
- **古いテンプレート名は拒否されることがあります。** 最初の `apply` はテンプレートを作成した後、endpoint で `400 endpoint template names must be unique` により失敗しました。REST を直接呼んでも同じで、新しい名前なら通ります。`template_name` の既定値を `hol-hello-worker-v2` に変えました。
- **SSH：`ssh.direct` が現れるまで 4 分以上かかりました**（EUR-IS-1）。sshd は応答しましたが、このマシンのキーがアカウントに登録されていないと考え、ログインは試しませんでした。この判断は誤りでした。2026-11-26 にはアカウントのキーが Pod に入り、ログインできました（[#156](https://github.com/litkhai/notes-on-runpod/issues/156)）。

**2026-11-26 からデフォルトのイメージは `runpod/pytorch:2.2.0-cu1281-torch291-ubuntu2404`**（[#143](https://github.com/litkhai/notes-on-runpod/issues/143)）。それまでは 1.0.7。CUDA 12.8 と torch 2.9.1 は同じです。`terraform validate` は通過し、`apply` は再実行していません。イメージ自体は REST v2 の GPU Pod（L4、Secure）で確認しました。SSH、`torch.cuda.is_available()` と CUDA の行列積、`startJupyter` で作成して 126 秒後の 8888 プロキシの JupyterLab です。

**`apply` 後の SSH ログイン、2026-11-26**（[#156](https://github.com/litkhai/notes-on-runpod/issues/156)）。EU-RO-1 の RTX 4090、$0.89/hr、デフォルトイメージ 2.2.0（18 秒前の試行では 4 種類の GPU すべてで容量なし）。`apply` 開始から 102 秒後に `ssh.direct` が現れ、このマシンの `~/.ssh/id_ed25519` で初回からログインできました。`nvidia-smi` はドライバ 595.112.07 の RTX 4090 を表示し、torch 2.9.1+cu128 で CUDA の行列積が動きました。この構成はキーを送りません。コンテナの PID 1 に `PUBLIC_KEY` があり、`authorized_keys` には 2 本のキーがあったので、アカウントのキーが Pod に入っています。2026-11-24 の「キーが登録されていない」という記録は誤りでした。`destroy` で Pod を削除し、全体で 109 秒、約 USD 0.03。

このページの残りはプロバイダー 1.0.8 についての記述で、10 月の実行の記録として残しています。

### プロバイダー 2.2.0（2026-12-14）

2.1.0（2026-12-10）と 2.2.0（2026-12-11）は `runpod/terraform-provider-runpod` の GitHub リリースとして出ましたが、2026-12-14 時点で Terraform Registry の最新はまだ 2.0.0 で、`= 2.2.0` で `init -upgrade` すると失敗します。ラボは `= 2.0.0` のままです。実行は 2.2.0 リリースの `darwin_arm64` zip（`SHA256SUMS` とチェックサム一致）を CLI 設定の `filesystem_mirror` で使い、Terraform 1.17.2、GraphQL 権限のないラボ用キーで行いました（[#200](https://github.com/litkhai/notes-on-runpod/issues/200)）。記録：[`provider_2.2.0_2026-12-14.json`](https://github.com/litkhai/notes-on-runpod/blob/main/terraform/results/provider_2.2.0_2026-12-14.json)。

| 手順 | 結果 |
|---|---|
| 2.0.0 の設定を 2.2.0 で plan | `02-pod`、`01-endpoint` ともに終了コード 0、変更なし |
| 既存 Pod（2.0.0 で作成）の名前変更 | 2.6 秒で適用されましたが、plan に `env` の変更もあり、**コンテナが再起動しました**：PID 1 は 21 秒から約 25 秒後に 23 秒、SSH アドレスも変わりました。変更履歴は名前変更でもう再起動しないとしています |
| 2.2.0 で作った Pod の名前変更（2026-12-24、[#208](https://github.com/litkhai/notes-on-runpod/issues/208)） | **同じく再起動しました。** 設定値で変わったのは `name` だけです。PID 1 は 84 秒から 31 秒後に 24 秒になり、`/root` に書いたファイルは消え、SSH アドレスも変わりました。2.2.0 のソースでは、名前変更時に `image` と変更のない `env` は送りませんが、`disk`、`ports`、`mounts` は送ります。どれが再起動の原因かは切り分けていません |
| その Pod に `wait_for_ready = true` を追加 | インプレース更新、再起動なし（PID 1 26 秒 → 44 秒） |
| `wait_for_ready = true` で新しい Pod | `apply` 110.9 秒（なしでは 2.1 秒）、3 秒後に SSH と `nvidia-smi` が応答 |
| 2.2.0 での `01-endpoint` | `/runsync` 1 回：32.4 秒で `Hello, Terraform!`（コールドスタート）。`destroy` 5.8 秒 |
| すべての plan での警告 | "GraphQL shim" からの `API returned status 401`：プロバイダーは非推奨の `machine_id`、`volume_encrypted`（Pod）と `users`（endpoint）を GraphQL で読み、GraphQL 権限のないキーでは null にします。2.0.0 と同じ警告で、エラーではありません |

**`wait_for_ready` 後の JupyterLab、2026-12-24**（[#208](https://github.com/litkhai/notes-on-runpod/issues/208)）。RTX 2000 Ada で `apply` は 77.3 秒でした。ブラウザまたは curl の User-Agent では、`apply` 終了から 3 秒以内に `/api` が 200 を返し、`/` は 10 秒以内に 404 から `/lab` へのリダイレクトに変わりました。Python の既定 User-Agent は、同じ Pod に同じ時刻に送っても、確認した 65 秒間ずっと 403（Cloudflare "Access denied"）でした。2026-12-14 の 5 分間の 403 はこれが原因です。スクリプトからプロキシを呼ぶときは User-Agent を指定してください。ノートブック画面をブラウザで開く確認はしていません。Pod は $0.24/hr で 5 分未満動かし、約 USD 0.02 です。記録：[`provider_2.2.0_2026-12-24.json`](https://github.com/litkhai/notes-on-runpod/blob/main/terraform/results/provider_2.2.0_2026-12-24.json)。

### 最初に読んでください：2 つのブロッキング問題

<div class="danger" markdown="1">
**1. Terraform 1.5.x ではこの provider をインストールできません。**

```
error decoding signing key: openpgp: invalid data: armor invalid
```

**Terraform 1.6 以上**が必要です。1.15.8 で確認しました。BUSL ライセンス変更の後、Homebrew の `terraform` formula は 1.5.7 で凍結されているため、`brew install terraform` では動かないバージョンが入ります。`brew install hashicorp/tap/terraform` を使ってください。
</div>

<div class="danger" markdown="1">
**2. Provider v1.0.9 は公開されていますが使えません。**

`endpoint_jobs` と `endpoint_workers` の data source が、`Required`、`Optional`、`Computed` のいずれも設定されていない属性を宣言しているため、Terraform は provider の schema をまったく読み込めません。`validate`、`plan`、`apply` のいずれも、すべてのコマンドが失敗します。

```
Error converting data source schema: The schema for the data source
"runpod_endpoint_workers" couldn't be converted into a usable type.
AttributeName("workers"): must have Required, Optional, or Computed set..
```

これらのラボは**厳密に** `= 1.0.8` に固定しています。`~> 1.0.8` のような範囲指定は黙って 1.0.9 に解決され、壊れます。
</div>

### 1.0.8 と 1.0.9 の schema の違い

provider 自体のサンプルは 1.0.9 向けで、1.0.8 では動きません。

| | v1.0.8（ここで使用） | v1.0.9（壊れている） |
|---|---|---|
| `runpod_endpoint` のイメージ | `template_id` → `runpod_template` 経由 | `image_name` を直接指定 |
| GPU の選択 | `gpu_type_ids`（リスト、優先順） | `gpu_type_id`（単一の文字列） |

1.0.8 では endpoint は 2 つのリソースで構成されます。イメージを持つ template を登録し、endpoint がそれを指すようにします。このほうがコンソールの構造に忠実で、1 つの template で複数の endpoint を支えられます。

また、上流の `examples/network_volume/main.tf` は `runpod_network_volume` に `type = ...` を設定していますが、1.0.8 にはそのような属性はありません（あるのは `storage_tier` です）。上流のサンプルは動くコードではなく、スケッチとして扱ってください。

### 実際の API に対する検証

本物のキーで読み取り専用の呼び出しと `terraform plan` を実行しました。何も作成しておらず、課金もありません。

| チェック | 結果 |
|---|---|
| 1.15.8 での `terraform init` | Provider `= 1.0.8` が問題なくインストールされる |
| 両ラボの `terraform validate` | 成功 |
| `01-endpoint` での `terraform plan` | `Plan: 2 to add, 0 to change, 0 to destroy` |
| `gpu_type_ids` のデフォルト | どちらも 48 種類の GPU タイプを含むライブカタログに存在 |
| `data_center_id` のデフォルト（当時は `US-KS-2`） | `US-KS-2` は 49 件の中に存在し、`global_network = true`。現在は `EU-RO-1`、後述 |

"2 to add" までたどり着けたことに意味があります。provider が認証され、schema が一致し、何も拒否されていません。リソースを作成するのは `apply` だけです。

**2026-10-11、`01-endpoint` での `apply` と `destroy`**（Terraform 1.16.4、provider 1.0.8）：両方のリソースが作成され、直後の `plan` は変更なしを示し、`destroy` 後にアカウントは空になりました。2 つの回避策が必要でした。

| 何が起きたか | `main.tf` での修正 |
|---|---|
| `runpod_template` で `Provider produced inconsistent result after apply`。`.readme`、`.container_registry_auth_id`、`.ports` に値が入って返ってきた。template は tainted のまま残った | `readme = ""`、`container_registry_auth_id = ""`、`ports = ["8888/http", "22/tcp"]`（`[]` は保持されない） |
| `runpod_endpoint` の `.network_volume_id` でも同じ | `network_volume_id = ""` |

イメージは template が単独で pull できるものでなければなりません。コンソールでビルドした `registry.runpod.net` のイメージは `Failed to get Hub registry auth` で失敗します。

**2026-10-20、`01-endpoint` でのリクエスト処理**（同じ Terraform と provider、イメージは Lab 01 から `--platform linux/amd64` でビルドして Docker Hub に push した `docker.io/litkhai/hello-worker:v1.0.0`）：`apply` は両リソースをそれぞれ 1 s で作成しました。`{"input": {"name": "Terraform"}}` を付けた 1 回の `/run` は `COMPLETED` と `{"greeting": "Hello, Terraform!"}` を返し、`delayTime` 6,280 ms、`executionTime` 57 ms で、`gpu_type_ids` の最初の項目である RTX 4090 上で動きました。worker のログには digest による pull、SDK 1.12.0 の 7 つの fitness チェックすべての通過、そして job の `Started.` と `Finished.` が記録されていました。`destroy` で両方が削除され、`hol-hello-worker` という名前の template も endpoint も残らず、`currentSpendPerHr` は 0 でした。

**2026-10-16、`02-pod` での `apply` と `destroy`**（Terraform 1.16.4、provider 1.0.8、イメージ `runpod/pytorch:1.0.7-cu1281-torch291-ubuntu2404`）：3 回実行し、すべて削除しました。アカウントには Pod も network volume も残らず、`currentSpendPerHr` は 0 でした。

| 実行 | 結果 |
|---|---|
| network volume なし | 2 s で `Apply complete`。約 3 分後に SSH ポートが公開。`ssh root@<ip> -p <port>` が動作し、`nvidia-smi` と `torch.cuda.is_available()` は True。`destroy` もきれいに完了 |
| `EU-RO-1` の 20 GB network volume あり | volume と Pod が作成された。Pod は `EU-RO-1` に配置され、volume は `/workspace` にマウント（ネットワークファイルシステム）。ファイルを書き込んで読み戻せた。`destroy` で両方が削除された |
| `lifecycle { ignore_changes = [machine_id] }` あり | `apply` 直後の `plan` はリソースの変更を示さず、output の値だけを表示 |

わかったこと：

| 発見 | 影響 |
|---|---|
| **`gpu_type_id` は送信されません。** provider の作成リクエストには GPU のフィールドがないため、Runpod は空き状況で選びます（`gpuTypePriority` のデフォルトは `availability`） | RTX A4500（$0.25/hr）を指定したのに、どの Pod も $0.89/hr の RTX 4090 で立ち上がり、state には A4500 と書かれたままだった。`apply` の後は `cost_per_hr` を確認すること |
| **`machine_id` がドリフトします。** Read は Pod が配置されたマシンを保存しますが、この属性は Optional であって Computed ではありません | 上記の `ignore_changes` がないと、`apply` 後の毎回の `plan` が in-place の更新を提案する |
| **`start_ssh` / `start_jupyter` も送信されません** | それでも SSH は動いた。イメージがデフォルトで 22 番ポートを公開しているため。Jupyter は未確認 |
| **volume のデータセンターはストレージに対応している必要があります。** 以前のデフォルトの `US-KS-2` は `storageSupport = false` を返した | デフォルトを `EU-RO-1` に変更。apply の前に `dataCenters { id storageSupport }` を確認すること |

**Jupyter：2026-11-26 に確認**（[#161](https://github.com/litkhai/notes-on-runpod/issues/161)）。provider 2.0.0 は `start_jupyter`（デフォルト `true`）を送るようになりました。EU-RO-1 の RTX 2000 Ada、$0.24/hr（在庫のあった最初の GPU）で、`apply` の 126 秒後に 8888 プロキシが *Jupyter Server* のログインページを返し、Pod の `ports` は `8888/http`、`22/tcp` でした。`destroy` も問題なく、全体で 133 秒、約 USD 0.01。

<div class="note" markdown="1">
GPU やデータセンターの ID を推測しないでください。`data "runpod_data_centers"` と `data "runpod_gpu_types"` から読み取ってください。data source だけの設定は `apply` しても何も作成しません。
</div>

### 最初の apply から得た教訓

2026-10-11 に `01-endpoint` で `apply` → リクエスト → `destroy` を実行した結果から：

| 教訓 | 根拠 |
|---|---|
| **`plan` が通っても `apply` が通るとは限りません。** `plan` は schema に対して設定を検証するだけで、API が返すものを見るのは `apply` だけです | `plan` は `2 to add` だったが、その後 `apply` は API が埋めた値のせいで 2 回失敗した |
| **失敗した `apply` でも実際のリソースが作られることがあります。** エラーの後は終了コードだけでなく、`terraform state list` とアカウントを確認してください | template はアカウントに存在し、state では `tainted` になっていた。次の `apply` で置き換えられ、`destroy` で削除された |
| **apply の前に Optional だが Computed ではない属性を洗い出してください。** `terraform providers schema -json` で一覧できます。API が値を埋めるものは、API が返す値を明示的に設定します | `readme`、`container_registry_auth_id`、`ports`、`network_volume_id` |
| **`apply` の直後にドリフトを確認してください。** 設定と実際の状態が一致していれば `terraform plan -detailed-exitcode` は 0 を返します | 修正後は 0 を返した |
| **`destroy` の後にアカウントが空であることを確認してください。** template と endpoint を一覧し、`myself { currentSpendPerHr }` を読みます | `hol-*` の template なし、余分な endpoint なし、支出 0 |
| **template が単独で pull できるイメージを使ってください。** コンソールの GitHub ビルドは `registry.runpod.net` に置かれ、そこはコンソールが作成した template にしか提供しません | すべての worker で `Failed to get Hub registry auth` |

### 認証

provider は環境変数から `RUNPOD_API_KEY` を読み取るため、`.tf` や `.tfvars` ファイルにキーを書くことはありません。provider ブロックは意図的に空にしています。

```hcl
provider "runpod" {}
```

### ワークフロー

```bash
cd terraform/01-endpoint
cp terraform.tfvars.example terraform.tfvars   # set your image_name
set -a; . ../../.env; set +a

terraform init
terraform plan       # always read this before applying
terraform apply
terraform output test_command

terraform destroy    # when finished
```

### State ファイル

`terraform.tfstate` には provider が返したものすべてが平文で記録されます。リポジトリの `.gitignore` は `*.tfstate*`、`*.tfvars`、`.terraform/` を対象にしつつ、`.terraform.lock.hcl` は意図的に残しています。これは provider のハッシュを固定するもので、バージョン管理に含めるべきものです。

<div class="warn" markdown="1">
仮定の話ではありません。Runpod の公式 provider リポジトリには `examples/pytorch/terraform.tfstate` がコミットされています。この習慣を真似しないでください。
</div>

[リポジトリのトラック全体 →](https://github.com/litkhai/notes-on-runpod/tree/main/terraform)

</div>
