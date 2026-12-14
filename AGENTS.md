# AGENTS.md

> Harness: khai-harness core@8f514e8 · context public · bilingual yes

Conventions are in [`README.md`](./README.md) → *How This Repository Works*.
What has been run and what has not: [`STATUS.md`](./STATUS.md).
Written is not deployed — check `STATUS.md` before saying something works.

## Never (besides the shared principles below)

- **Put a count in a heading.** "three places a model can live" broke when a
  fourth row was added under it.
- **Write about the document.** Not "this section covers X" — say the thing.

## Before committing

```bash
python3 scripts/check-docs.py -v
```

Bilingual heading parity, code fences, table columns, `.lang` blocks,
nav-to-permalink consistency, internal links, tracked secrets.
`.githooks/pre-commit` runs it when Markdown is staged, together with gitleaks;
it blocks the commit when gitleaks is not installed. The `checks` workflow
repeats everything on the pull request.

## Not guessable

- **Renamed from `runpod-hols` on 2026-12-14** (#201). GitHub redirects the old
  repository URLs. Kept on purpose: User-Agent strings `runpod-hols-*` (they
  match recorded runs), Docker images `litkhai/runpod-hols-*`, the site's
  `localStorage` keys `runpod-hols-theme` / `-lang`, API key names, the Vercel
  project name `runpod-hols`. The old Pages path `litkhai.github.io/runpod-hols`
  is served by stubs in the `litkhai.github.io` repository (`redirect/runpod-hols/`).
- **No local Jekyll.** Rendering is verified by pushing and fetching the
  deployed page.
- **Page dates come from git at build time.** `docs/_bin/last-modified.sh` runs
  before `jekyll build` on Vercel and writes the gitignored
  `docs/_data/last_modified.json`; a shallow clone it cannot deepen shows no date,
  not a wrong one. It is the page's last change, not a verification date — those
  stay per claim in the text.
- **Select workflow runs by `headSha`.** Listing the newest run right after a
  push returns the previous commit's often enough to mislead.
- **Stuck deploy:** `gh run cancel <id>`, then
  `gh workflow run pages.yml --ref main`. `gh run rerun` is rejected while live.
- **A Liquid `|` is not a table column.** `{{ '/x/' | relative_url }}` never
  reaches the rendered table. Strip Liquid before counting.
- **Labs run from their own venv:** `<lab>/.venv/bin/python`.
- **GitHub builds are console-only.** REST v2 (75 paths on 2026-11-24, 86 on 2026-12-07) reads
  builds (`GET /v2/serverless/{id}/builds`) but none start one; `POST /v2/serverless`
  takes a `templateId` or an image. REST v1 (`rest.runpod.io`) is gone since 2026-11-15.
- **A provider newer than the registry** (Terraform `runpod/runpod` 2.1.0 and
  2.2.0 were GitHub releases only on 2026-12-14): verify the release zip against
  its `SHA256SUMS`, serve it from a `filesystem_mirror` named in a CLI config
  (`TF_CLI_CONFIG_FILE`), and fail the script when `init -upgrade` fails — the
  first run kept going on the old provider and every later step failed.
- **Scratch venvs under `/private/tmp` disappear.** macOS cleanup emptied one
  between two runs on 2026-12-14. Rebuild a version-specific venv before each
  run; keep results in the repository as soon as a run ends.
- **Repo doc and site page are separate files** — `sdk/worker.md` and
  `docs/sdk-worker.md`. Change both. A verification pass caught `VolumeCache`
  living only in the repo copy while the site page linked to it.

<!-- harness:core start — khai-harness core@8f514e8 · context public · 손으로 고치지 마세요 -->
**Context: public.** Public sources only — nothing from company connectors, internal hosts, internal wikis or
private repositories, and no link to them. gitleaks must pass before every commit. Claims name what was run.

## core — procedure for every repository and agent

The repository's own `AGENTS.md` adds its norms; this file does not repeat them.
Details are read on demand from `reference/`, never loaded automatically.

### Principles
<!-- from: runpod-hols AGENTS.md "Never" (3 of 5; the other two stay there) -->
- **Never spend without asking.** Deploying, launching paid compute, `terraform apply`. Read-only queries need no permission.
- **Never state a version, API shape or limit from memory.** Read the installed source, the live API or the published spec, and record in the page how it was confirmed.
- **Never commit secrets** — see Secrets.

### Evidence
<!-- from: runpod-hols AGENTS.md "Mistakes already made" (6 rows) -->
| What happened | Lesson |
|---|---|
| A log limit was documented as 10 MB, copying the SDK's own comment; the constant was 4096 | Vendor comments are not evidence |
| An SDK pin was bumped and "read at 1.11.0" stayed in six files | Version claims have locations; grep for all of them |
| A section was inserted at an anchor a previous trim had removed — the edit silently no-op'd | Assert the anchor exists before replacing |
| "The index lacks the repo" was claimed; the control query also returned zero | A negative with no positive control is not a result |
| A docs checker passed on its first run | Passing proves nothing. Inject the fault and watch it fire |
| Paths were flip-flopped instead of reading the build documentation | Find the documentation first. When it does not exist, say so |

### Verification claims
<!-- from: clickhouse-hols AGENTS.md "Verification claims" + "Running labs" (same rule in the 4 split repos) -->
Docs state the version a thing was verified against (e.g. *"Verified on <product> <version>"*).
Only write or update that line when it was actually executed end to end against that version.
If you change something without running it, leave the existing claim alone and say what was not re-run.
A green run of a narrower check (a smoke run on a newer image, a plan or validate) is not a reason to change it.

### Tracking work
<!-- from: clickhouse-hols AGENTS.md "Tracking work" (same text in the 4 split repos) -->
Planned work, re-verification and follow-ups are **issues**; every change lands through a
**pull request** that references its issue (`Closes #N`). `STATUS.md` is a snapshot of the
current state and links to the open issues instead of keeping its own to-do list. When you find
something to do that you are not doing now, open an issue rather than writing it into a README
or `STATUS.md`. Labels: `re-verify` (changed but not re-run), `enhancement`, `docs`, `ops`, `security`.

### Model roles
<!-- from: clickhouse-hols AGENTS.md "Model roles" (same text in the 4 split repos) -->
| Role | Model | Does |
|---|---|---|
| Lead | **Opus** | Plans and designs, writes and updates docs (READMEs, `AGENTS.md`, `STATUS.md`, issues, PR descriptions), splits the work into tasks, reviews what comes back |
| Implementer | **Sonnet** | Writes the code, scripts and SQL for a task the lead hands over, runs the checks, opens the PR |
| Status checker | **Haiku** | Read-only: CI results (and `smoke`, where the repository has one), open issues and PRs, link and syntax checks, what changed since the last look |

The lead gives the implementer one issue at a time with the design and the files to touch; the
implementer does not change the design or the docs' claims on its own. Only a real end-to-end
run updates a verification claim, whichever model ran it.
A repository whose `AGENTS.md` has its own model-roles table uses that table instead (models differ between personal and company work).

### Bilingual docs
<!-- from: clickhouse-hols AGENTS.md "Bilingual parity" -->
In a repository that declares `bilingual yes`: one README per lab, English first, `## English` / `## 한국어`.
When you edit substance in one language, edit the other. Details: `reference/bilingual.md`.
Site pages (`docs/*.md`) also carry `## 简体中文` and `## 日本語` blocks (`data-lang="zh"`, `"ja"`), translated from English; a site edit updates all four (#48).

### Secrets
<!-- from: clickhouse-hols AGENTS.md "Before you commit" (gitleaks, core.hooksPath, hygiene) + runpod-hols "Never" (.env) -->
- Enable the guard once per clone: `git config core.hooksPath .githooks` (gitleaks).
- Never track a file that a `.gitignore` rule matches — ignore rules do not apply retroactively.
- No host paths (`/Users/…`, `/home/…`) in non-markdown files — derive paths from `BASH_SOURCE` or `__file__`.
- Never commit Terraform state or any zip-shaped file (a saved `tfplan` embeds the whole state).
- `.env` holds a live key, mode 600, gitignored.

### Customer identifiers
<!-- new: DESIGN v2 decision 6 -->
No customer names, hosts, accounts or alias maps in any repository. When text looks like one —
a name, a domain, a number with no source — do not write it; stop and ask.

### Roles (for runtimes that read only this file)
<!-- new: DESIGN v2 §4.1 — Claude Code reads the same roles from runtime/claude-code/agents/ -->
- `dev` implements one task from its `spec.md`; touches only `allowed`; runs every `verify` line and pastes the output; reports files changed, commands and output, what was not run, gaps in the spec.
- `sa` designs deliverables; every number carries its grade: measured (when, configuration) · vendor doc (link, date read) · unmeasured (marked as a hypothesis).
- `status` is read-only: CI (pick runs by `headSha`), open issues and PRs, drift, changes since the last check.
- If `AGENTS.md` and `spec.md` conflict, stop and ask.
<!-- harness:core end -->
