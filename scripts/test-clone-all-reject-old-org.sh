#!/bin/sh
# Prove that test-clone-all.sh rejects the old linkja org as the default in
# clone-all.sh. Uses local bare stand-in repos with network protocols blocked,
# and passes only when test-clone-all.sh exits non-zero with
# "FAIL: cannot mirror linkja-workspace from https://github.com/linkja".
# Usage: scripts/test-clone-all-reject-old-org.sh
set -eu
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_COMMON_DIR GIT_OBJECT_DIRECTORY
unset GIT_CONFIG_COUNT GIT_CONFIG_PARAMETERS GIT_ALLOW_PROTOCOL LINKJA_GIT_BASE

here=$(cd "$(dirname "$0")" && pwd)
old_org="https://github.com/linkja"

current_default=$(sed -n 's/^base=.*:-\(.*\)}$/\1/p' "$here/clone-all.sh")
[ -n "$current_default" ] || { echo "FAIL: no default address found in clone-all.sh"; exit 1; }
current_default=${current_default%/}
[ "$current_default" != "$old_org" ] || { echo "FAIL: clone-all.sh already defaults to $old_org"; exit 1; }

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
trap 'exit 1' INT TERM

# Make one seed bare repo with master, develop, two commits and a tracked file,
# so test-clone-all.sh runs to completion if it ignores the mutated default.
seed="$work/seed-work"
mkdir -p "$seed"
git -C "$seed" init -q -b master
printf 'stand-in\n' > "$seed/README"
git -C "$seed" add README
git -C "$seed" -c user.name=test -c user.email=test@example.invalid commit -q -m "first commit"
git -C "$seed" -c user.name=test -c user.email=test@example.invalid commit -q --allow-empty -m "second commit"
git -C "$seed" branch develop
git clone --quiet --bare "$seed" "$work/seed.git"

# Match real GitHub: the old linkja org holds every listed repo except
# linkja-workspace, while the current org holds all of them.
mkdir -p "$work/old-org" "$work/current-org"
while read -r repo || [ -n "$repo" ]; do
  [ -n "$repo" ] || continue
  cp -R "$work/seed.git" "$work/current-org/$repo.git"
  if [ "$repo" != "linkja-workspace" ]; then
    cp -R "$work/seed.git" "$work/old-org/$repo.git"
  fi
done < "$here/repos.txt"

mkdir -p "$work/scripts"
cp "$here/test-clone-all.sh" "$here/repos.txt" "$work/scripts/"
sed 's|^\(base=.*:-\).*\(}\)$|\1'"$old_org"'\2|' \
  "$here/clone-all.sh" > "$work/scripts/clone-all.sh"
chmod +x "$work/scripts/clone-all.sh" "$work/scripts/test-clone-all.sh"

mutated_default=$(sed -n 's/^base=.*:-\(.*\)}$/\1/p' "$work/scripts/clone-all.sh")
[ "$mutated_default" = "$old_org" ] || {
  echo "FAIL: mutated clone-all.sh default is '$mutated_default', want '$old_org'"
  exit 1
}

# Redirect both org URLs to the local stand-ins and block all network protocols.
gitconfig="$work/gitconfig"
git config --file "$gitconfig" protocol.allow never
git config --file "$gitconfig" protocol.file.allow always
git config --file "$gitconfig" "url.$work/old-org/.insteadOf" "$old_org/"
git config --file "$gitconfig" "url.$work/current-org/.insteadOf" "$current_default/"

set +e
out=$(
  GIT_CONFIG_GLOBAL="$gitconfig" \
  GIT_CONFIG_NOSYSTEM=1 \
  GIT_TERMINAL_PROMPT=0 \
  "$work/scripts/test-clone-all.sh" 2>&1 </dev/null
)
rc=$?
set -e

if [ "$rc" -eq 0 ]; then
  echo "FAIL: test-clone-all.sh passed with old org default ($old_org)"
  printf '%s\n' "$out"
  exit 1
fi

if ! printf '%s\n' "$out" | grep -qxF "FAIL: cannot mirror linkja-workspace from $old_org"; then
  echo "FAIL: expected 'FAIL: cannot mirror linkja-workspace from $old_org', got exit $rc:"
  printf '%s\n' "$out"
  exit 1
fi

echo "PASS: test-clone-all.sh rejected old org default ($old_org)"
