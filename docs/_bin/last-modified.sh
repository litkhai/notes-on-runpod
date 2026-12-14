#!/usr/bin/env bash
# Writes docs/_data/last_modified.json: page file -> date (YYYY-MM-DD) of the
# last commit that changed it. Runs before `jekyll build` on Vercel.
# Vercel clones shallowly, and a shallow history gives wrong dates. The script
# tries to deepen it, then falls back to a blobless clone of the public
# repository. If neither works the file stays empty and the layout shows no
# date rather than a wrong one.
# 페이지 파일별 마지막 커밋 날짜를 docs/_data/last_modified.json 에 쓴다.
# Vercel 은 얕게 클론하고, 얕은 기록은 날짜가 틀린다. 기록을 늘려 보고, 안 되면
# 공개 저장소를 blob 없이 새로 클론한다. 둘 다 안 되면 빈 파일을 남겨
# 레이아웃이 틀린 날짜 대신 아무것도 표시하지 않게 한다.
set -u
REPO_URL=https://github.com/litkhai/notes-on-runpod.git
cd "$(dirname "$0")/.." || exit 0          # docs/
out=_data/last_modified.json
mkdir -p _data
echo '{}' > "$out"
log() { echo "last-modified: $*" >&2; }

git_dir=""; rev=HEAD; prefix=""
if git rev-parse --git-dir >/dev/null 2>&1; then
  prefix=$(git rev-parse --show-prefix)     # "docs/"
  rev=$(git rev-parse HEAD)
  if [ "$(git rev-parse --is-shallow-repository)" = true ]; then
    git fetch --quiet --unshallow 2>&1 | sed 's/^/last-modified: fetch origin: /' >&2
    [ "$(git rev-parse --is-shallow-repository)" = true ] && \
      git fetch --quiet --unshallow "$REPO_URL" 2>&1 | sed 's/^/last-modified: fetch public: /' >&2
  fi
  [ "$(git rev-parse --is-shallow-repository)" = true ] || git_dir=$(git rev-parse --absolute-git-dir)
else
  log "no git repository here"
  rev=${VERCEL_GIT_COMMIT_SHA:-HEAD}; prefix=docs/
fi

if [ -z "$git_dir" ]; then
  tmp=$(mktemp -d)
  if git clone --quiet --bare --filter=blob:none "$REPO_URL" "$tmp/repo.git" 2>&1 \
       | sed 's/^/last-modified: clone: /' >&2 \
     && git --git-dir "$tmp/repo.git" cat-file -e "$rev^{commit}" 2>/dev/null; then
    git_dir="$tmp/repo.git"; log "using a blobless clone at $rev"
  else
    log "history not available; dates omitted"; exit 0
  fi
fi

{
  echo '{'
  sep=''
  for f in *.md; do
    d=$(git --git-dir "$git_dir" log -1 --format=%cs "$rev" -- "$prefix$f")
    [ -n "$d" ] || continue
    printf '%s  "%s": "%s"' "$sep" "$f" "$d"
    sep=$',\n'
  done
  printf '\n}\n'
} > "$out"
log "$(grep -c '": "' "$out") pages dated"
