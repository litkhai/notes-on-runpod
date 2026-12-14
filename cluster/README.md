# Cluster Track

[English](#english) | [한국어](#한국어)

> **Status:** [01-pytorch-distributed](./01-pytorch-distributed/) stage 1 done (2026-11-07, one Pod with two GPUs); stage 2 on an Instant Cluster waits for capacity ([#52](https://github.com/litkhai/notes-on-runpod/issues/52)).
> **상태:** [01-pytorch-distributed](./01-pytorch-distributed/) 1단계 완료 (2026-11-07, GPU 두 장짜리 Pod 한 대). Instant Cluster 에서 하는 2단계는 자리를 기다린다 ([#52](https://github.com/litkhai/notes-on-runpod/issues/52)).

---

## English

[Instant Clusters](https://docs.runpod.io/instant-clusters) are Runpod's **multi-node** offering: fully managed clusters with high-speed interconnect for distributed training and large-scale inference.

### What They Are

| Property | Value |
|---|---|
| GPUs | B200, H200, H100, A100 |
| Cluster size | 2–8 nodes (16–64 GPUs); up to 512 GPUs via sales |
| Interconnect | 1600–3200 Gbps between nodes, exposed as `ens1`–`ens8` |
| Frameworks | PyTorch distributed, TensorFlow, Slurm, Axolotl |

Clusters give you more GPUs, not more privilege — they run as Docker containers, so MIG partitioning stays out of reach. See [GPU Topology](../gpu-topology/README.md).

### Possible Labs

| Lab | Contents |
|---|---|
| [01-pytorch-distributed](./01-pytorch-distributed/) | `torchrun` and NCCL: 2 GPUs in one Pod (done), then 2 nodes × 8 GPUs |
| 02-slurm-cluster | Deploy a managed Slurm cluster and submit a job |
| 03-axolotl-finetune | Multi-node LLM fine-tuning with Axolotl |

### Why This Is Deferred

Instant Clusters are considerably more expensive than a single Pod — you lease multiple multi-GPU nodes at once, billed for the whole cluster. The Serverless and Pod tracks should be solid first, since cluster work is mostly "the Pod workflow, multiplied, with distributed-training concerns layered on."

### References

| Resource | Notes |
|---|---|
| [Instant Clusters overview](https://docs.runpod.io/instant-clusters) | Product concepts |
| [PyTorch guide](https://docs.runpod.io/instant-clusters/pytorch) | Multi-node distributed training |
| [Slurm guide](https://docs.runpod.io/instant-clusters/slurm-clusters) | Managed Slurm |
| [Axolotl guide](https://docs.runpod.io/instant-clusters/axolotl) | LLM fine-tuning |
| [Configuration](https://docs.runpod.io/instant-clusters/configuration) | Environment variables, network interfaces |
| [Scaling](https://docs.runpod.io/instant-clusters/scale-clusters) | Larger clusters |
| [Observability](https://docs.runpod.io/instant-clusters/cluster-observability) | Monitoring |
| [runpod/containers — pytorch-cluster](https://github.com/runpod/containers/tree/main/official-templates/pytorch-cluster) | The cluster-oriented PyTorch image |

---

## 한국어

[Instant Clusters](https://docs.runpod.io/instant-clusters) 는 Runpod 의 **다중 노드** 제품입니다. 분산 학습과 대규모 추론을 위한, 고속 인터커넥트를 갖춘 완전관리형 클러스터입니다.

### 개요

| 항목 | 값 |
|---|---|
| GPU | B200, H200, H100, A100 |
| 클러스터 규모 | 2~8 노드 (16~64 GPU), 영업 문의 시 최대 512 GPU |
| 인터커넥트 | 노드 간 1600~3200 Gbps, `ens1`~`ens8` 인터페이스로 노출 |
| 프레임워크 | PyTorch distributed, TensorFlow, Slurm, Axolotl |

클러스터는 GPU 를 더 주는 것이지 권한을 더 주지 않습니다. Docker 컨테이너로 돌기 때문에 MIG 파티셔닝은 여전히 불가능합니다. [GPU Topology](../gpu-topology/README.md) 참조.

### 검토 중인 실습

| 실습 | 내용 |
|---|---|
| [01-pytorch-distributed](./01-pytorch-distributed/) | `torchrun` 과 NCCL: Pod 한 대의 GPU 2장 (완료), 그다음 노드 2개 × GPU 8장 |
| 02-slurm-cluster | 관리형 Slurm 클러스터 배포 및 잡 제출 |
| 03-axolotl-finetune | Axolotl 을 이용한 다중 노드 LLM 파인튜닝 |

### 보류하는 이유

Instant Cluster 는 Pod 한 대보다 비용이 상당히 큽니다. 멀티 GPU 노드를 여러 대 한꺼번에 임대하고 클러스터 전체에 대해 과금되기 때문입니다. 클러스터 작업은 대체로 "Pod 워크플로를 여러 배로 늘리고 그 위에 분산 학습 이슈를 얹은 것"에 가까우므로, Serverless 와 Pod 트랙을 먼저 탄탄히 다지는 편이 낫습니다.

### 참조 자료

| 리소스 | 비고 |
|---|---|
| [Instant Clusters overview](https://docs.runpod.io/instant-clusters) | 제품 개념 |
| [PyTorch guide](https://docs.runpod.io/instant-clusters/pytorch) | 다중 노드 분산 학습 |
| [Slurm guide](https://docs.runpod.io/instant-clusters/slurm-clusters) | 관리형 Slurm |
| [Axolotl guide](https://docs.runpod.io/instant-clusters/axolotl) | LLM 파인튜닝 |
| [Configuration](https://docs.runpod.io/instant-clusters/configuration) | 환경변수, 네트워크 인터페이스 |
| [Scaling](https://docs.runpod.io/instant-clusters/scale-clusters) | 대규모 클러스터 |
| [Observability](https://docs.runpod.io/instant-clusters/cluster-observability) | 모니터링 |
| [runpod/containers — pytorch-cluster](https://github.com/runpod/containers/tree/main/official-templates/pytorch-cluster) | 클러스터용 PyTorch 이미지 |
