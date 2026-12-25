#!/bin/sh
# Negative and boundary cases for the batchSize guard in test-golden-hashing.sh.
# Uses invented git repos in a temporary folder.
# Values that pass the guard stop at the missing test secret (cp:).
# Needs Java 25, git and python3.
set -eu
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_COMMON_DIR GIT_OBJECT_DIRECTORY

here=$(cd "$(dirname "$0")" && pwd)
hashing_test="$here/test-golden-hashing.sh"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

init_repo() {
  repo="$work/$1"
  mkdir -p "$repo"
  git -C "$repo" init -q
  git -C "$repo" -c user.name=test -c user.email=test@example.com commit -q --allow-empty -m "init"
}

init_repo linkja-crypto
init_repo linkja-matching
init_repo linkja-hashing
init_repo linkja-test-data

mkdir -p "$work/linkja-test-data/hashing"
python3 -c '
import sys
with open(sys.argv[1], "w") as f:
    f.write("id\n")
    for i in range(1001):
        f.write(f"{i}\n")
' "$work/linkja-test-data/hashing/project-data.csv"
git -C "$work/linkja-test-data" add hashing/project-data.csv
git -C "$work/linkja-test-data" -c user.name=test -c user.email=test@example.com commit -q -m "add test rows"

config_rel="src/main/resources/config.properties"
mkdir -p "$work/linkja-hashing/src/main/resources"

failed=0
run_case() {
  name=$1
  expected=$2
  content=$3
  printf '%s' "$content" > "$work/linkja-hashing/$config_rel"
  git -C "$work/linkja-hashing" add "$config_rel"
  git -C "$work/linkja-hashing" -c user.name=test -c user.email=test@example.com commit -q -m "$name"

  set +e
  out=$("$hashing_test" "$work" 2>&1)
  rc=$?
  set -e

  if [ "$rc" -eq 0 ]; then
    echo "FAIL [$name]: expected failure, got exit 0"
    failed=1
    return
  fi
  case $out in
    *"$expected"*)
      echo "PASS [$name]"
      ;;
    *)
      echo "FAIL [$name]: expected '$expected' in output, got:"
      echo "$out"
      failed=1
      ;;
  esac
}

run_case "overwrite-equals" "less than the 1001 test rows" "$(printf 'batchSize = 10000\nbatchSize=500\n')"
run_case "overwrite-space" "less than the 1001 test rows" "$(printf 'batchSize = 10000\nbatchSize 500\n')"
run_case "line-continuation" "less than the 1001 test rows" "$(printf 'batchSize = 10\\\n00\n')"
run_case "non-numeric" "is not a number" "$(printf 'batchSize = lots\n')"
run_case "missing" "batchSize is not set" "$(printf '# no batchSize\n')"
run_case "above-int-max" "Java int limit" "$(printf 'batchSize = 2147483648\n')"
run_case "huge-int" "Java int limit" "$(printf 'batchSize = 99999999999999999999\n')"
run_case "exact-rows" "cp: " "$(printf 'batchSize = 1001\n')"
run_case "int-max" "cp: " "$(printf 'batchSize = 2147483647\n')"

[ "$failed" -eq 0 ]
