#!/usr/bin/env bash
# Fails when a copied plugin (writing, agent-kit) differs from what scripts/publish-skills.py
# in the source repo produces at the commit its manifest names. Copies are edited at the
# source, never here.
#   SOURCE_REPO  owner/name of the source repo (fixed in the workflow, never read from a PR)
#   SOURCE_URL   clone URL (default: GitHub); a local path for testing
#   COPIED       space-separated plugin names that are copies
set -euo pipefail
SOURCE_URL="${SOURCE_URL:-https://github.com/$SOURCE_REPO.git}"
field() { python3 -I -c 'import json,sys; print(json.load(open(sys.argv[1])).get(sys.argv[2], ""))' "$1" "$2"; }
fail=0
for name in $COPIED; do
  dir="plugins/$name"
  [ -d "$dir" ] || continue
  m="$dir/.published.json"
  if [ ! -f "$m" ]; then
    echo "::error::$dir has no .published.json. Copied plugins are written only by scripts/publish-skills.py in $SOURCE_REPO."
    fail=1; continue
  fi
  repo=$(field "$m" sourceRepo); commit=$(field "$m" sourceCommit)
  if [ "$repo" != "$SOURCE_REPO" ]; then echo "::error::$m names source '$repo', expected $SOURCE_REPO"; fail=1; continue; fi
  if ! [[ "$commit" =~ ^[0-9a-f]{40}$ ]]; then echo "::error::$m has no full source commit"; fail=1; continue; fi
  rm -rf .src && git clone -q --filter=blob:none "$SOURCE_URL" .src
  if ! git -C .src merge-base --is-ancestor "$commit" origin/main 2>/dev/null; then
    echo "::error::$name: commit $commit is not on $SOURCE_REPO main"; fail=1; continue
  fi
  git -C .src -c advice.detachedHead=false checkout -q "$commit"
  python3 -I .src/scripts/publish-skills.py --check . --plugin "$name" || fail=1
done
for m in plugins/*/.published.json; do
  [ -e "$m" ] || continue
  n=$(basename "$(dirname "$m")")
  case " $COPIED " in *" $n "*) ;; *) echo "::error::plugins/$n carries a publish manifest but is not a copied plugin"; fail=1 ;; esac
done
rm -rf .src
[ "$fail" -eq 0 ] && echo "copied plugins: ok"
exit "$fail"
