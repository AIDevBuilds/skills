#!/usr/bin/env bash
# Runs every test file of the plugins in this repo, each from its own folder, and fails when one fails.
# Also checks that the two hooks that share a shell reader have the same copy of it.
set -uo pipefail
cd "$(dirname "$0")/../.." || exit 1
root=$PWD
failed=()
ran=0

git config --global user.name >/dev/null || export GIT_AUTHOR_NAME=test GIT_COMMITTER_NAME=test
git config --global user.email >/dev/null || export GIT_AUTHOR_EMAIL=test@example.com GIT_COMMITTER_EMAIL=test@example.com

while IFS= read -r file; do
  ran=$((ran + 1))
  echo "::group::$file"
  case "$file" in
    *.py) (cd "$root/$(dirname "$file")" && python3 "$(basename "$file")") ;;
    *) (cd "$root/$(dirname "$file")" && node --test "$(basename "$file")") ;;
  esac || failed+=("$file")
  echo "::endgroup::"
done < <(find plugins -name 'test_*.py' -o -name 'test_*.mjs' | sort)

if ! cmp plugins/dev/hooks/git-safety/shellparse.py plugins/dev/hooks/shell-safety/shellparse.py; then
  failed+=("shellparse.py: the two copies differ")
fi

echo "$ran test files, ${#failed[@]} failed"
[ "$ran" -gt 0 ] || exit 1
for f in ${failed[@]+"${failed[@]}"}; do echo "FAILED $f"; done
[ "${#failed[@]}" -eq 0 ]
