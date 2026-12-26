#!/bin/sh
# Negative and boundary cases for the batchSize guard and the output file count
# checks in test-golden-hashing.sh.
# Uses invented git repos in a temporary folder.
# batchSize values that pass the guard stop at the missing test secret (cp:).
# The file count cases use fake cmake, make, mvn and java, so nothing is built.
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

commit_config() {
  printf '%s' "$2" > "$work/linkja-hashing/$config_rel"
  git -C "$work/linkja-hashing" add "$config_rel"
  git -C "$work/linkja-hashing" -c user.name=test -c user.email=test@example.com commit -q -m "$1"
}

failed=0
check_run() {
  name=$1
  expected=$2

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

run_case() {
  commit_config "$1" "$3"
  check_run "$1" "$2"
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

# The file count checks come after the build and the hashing run. The fake tools
# build nothing. The fake java runs the real java for BatchSize.java. For the
# hashing run it writes the number of empty output files that a case asks for.
# It must come after the cases above, which need the test secret to be missing.
commit_config "file-counts" "$(printf 'batchSize = 10000\n')"
mkdir -p "$work/linkja-crypto/src/include"
: > "$work/linkja-crypto/src/include/.keep"
git -C "$work/linkja-crypto" add src/include/.keep
git -C "$work/linkja-crypto" -c user.name=test -c user.email=test@example.com commit -q -m "add include folder"
mkdir -p "$work/linkja-test-data/crypto/secret" "$work/linkja-test-data/matching" "$work/bin"
: > "$work/linkja-test-data/crypto/secret/linkja_secret.h"
: > "$work/linkja-test-data/matching/private-agg.key"
for tool in cmake make; do
  printf '#!/bin/sh\n' > "$work/bin/$tool"
done
cat > "$work/bin/mvn" <<'SH'
#!/bin/sh
set -eu
[ -z "${MVN_LOG:-}" ] || printf '%s\n' "$*" >> "$MVN_LOG"
n=0
if [ -n "${MVN_COUNT_FILE:-}" ]; then
  n=$(cat "$MVN_COUNT_FILE" 2>/dev/null || echo 0)
  n=$((n + 1))
  printf '%s\n' "$n" > "$MVN_COUNT_FILE"
fi
if [ "${MVN_FAIL_UNTIL:-0}" -gt 0 ] && [ "$n" -le "${MVN_FAIL_UNTIL:-0}" ]; then
  printf '%s\n' "${MVN_FAIL_MSG:-}" >&2
  exit 1
fi
SH
cat > "$work/bin/java" <<'SH'
#!/bin/sh
case "$*" in
  *BatchSize.java*) exec "$REAL_JAVA" "$@" ;;
  *--patientFile*) ;;
  *) exit 0 ;;
esac
write_files() { # count, name before the number, name after the number
  i=0
  while [ "$i" -lt "$1" ]; do
    i=$((i + 1))
    : > "data/input/$2$i$3"
  done
}
write_files "$HASH_FILES" hashes_ .enc
write_files "$HASH_FILES" hashes_ .csv
write_files "$CROSSWALK_FILES" DONOTSEND_crosswalk_ .csv
write_files "$INVALID_FILES" DONOTSEND_invaliddata_ .csv
SH
chmod +x "$work/bin/cmake" "$work/bin/make" "$work/bin/mvn" "$work/bin/java"
REAL_JAVA=$(command -v java)
export REAL_JAVA
PATH="$work/bin:$PATH"

# The numbers are the hash, crosswalk and invalid data files that the run writes.
count_case() {
  export HASH_FILES="$3" CROSSWALK_FILES="$4" INVALID_FILES="$5"
  check_run "$1" "$2"
}

# One file of each type passes the three checks and stops at the header of the
# empty hash file. So each case below fails only because of its own file type.
count_case "one-of-each" "FAIL: the header ends early" 1 1 1
count_case "no-hash" "FAIL: expected one hash file" 0 1 1
count_case "two-hash" "FAIL: expected one hash file" 2 1 1
count_case "no-crosswalk" "FAIL: expected one crosswalk file" 1 0 1
count_case "two-crosswalk" "FAIL: expected one crosswalk file" 1 2 1
count_case "no-invalid" "FAIL: expected one invalid data file" 1 1 0
count_case "two-invalid" "FAIL: expected one invalid data file" 1 1 2

mvn_count="$work/mvn-count"
mvn_log="$work/mvn-log"
msg_503_39='[ERROR] Could not transfer artifact org.linkja:linkja-core:pom:1.1.0 from/to linkja-mvn-repo (https://raw.githubusercontent.com/MRAIA-ORG/linkja-mvn-repo/master): status code: 503, reason phrase: Backend.max_conn reached (503)'
msg_503_310='[ERROR] Could not transfer artifact org.example:fake503:pom:1.0 from/to central (http://127.0.0.1:8000/repo): HTTP Status: 503'
args_try1='-B -q package -DskipTests'
args_retry='-B -q -U package -DskipTests'

run_mvn_case() {
  name=$1
  expected=$2
  fail_until=$3
  fail_msg=$4
  want_calls=$5
  want_args=$6

  rm -f "$mvn_count" "$mvn_log"
  set +e
  out=$(env HASH_FILES=1 CROSSWALK_FILES=1 INVALID_FILES=1 GOLDEN_MVN_RETRY_DELAY=0 \
    MVN_COUNT_FILE="$mvn_count" MVN_LOG="$mvn_log" \
    MVN_FAIL_UNTIL="$fail_until" MVN_FAIL_MSG="$fail_msg" \
    "$hashing_test" "$work" 2>&1)
  rc=$?
  set -e

  if [ "$rc" -eq 0 ]; then
    echo "FAIL [$name]: expected failure, got exit 0"
    failed=1
    return
  fi
  case $out in
    *"$expected"*) ;;
    *)
      echo "FAIL [$name]: expected '$expected' in output, got:"
      echo "$out"
      failed=1
      return
      ;;
  esac
  got_calls=$(cat "$mvn_count" 2>/dev/null || echo 0)
  got_args=$(cat "$mvn_log" 2>/dev/null || true)
  if [ "$got_calls" -ne "$want_calls" ] || [ "$got_args" != "$want_args" ]; then
    echo "FAIL [$name]: expected $want_calls mvn calls with expected args, got $got_calls:"
    echo "$got_args"
    failed=1
    return
  fi
  echo "PASS [$name]"
}

run_mvn_case "mvn-503-39-recovers-on-try-3" "FAIL: the header ends early" 2 "$msg_503_39" 4 \
  "$(printf '%s\n%s\n%s\n%s' "$args_try1" "$args_retry" "$args_retry" "$args_try1")"
run_mvn_case "mvn-503-310-recovers-on-try-3" "FAIL: the header ends early" 2 "$msg_503_310" 4 \
  "$(printf '%s\n%s\n%s\n%s' "$args_try1" "$args_retry" "$args_retry" "$args_try1")"
run_mvn_case "mvn-non-503-no-retry" "[ERROR] COMPILATION ERROR" 3 "[ERROR] COMPILATION ERROR" 1 "$args_try1"
run_mvn_case "mvn-503-exhausts-retries" "status code: 503" 5 "$msg_503_39" 3 \
  "$(printf '%s\n%s\n%s' "$args_try1" "$args_retry" "$args_retry")"

[ "$failed" -eq 0 ]
