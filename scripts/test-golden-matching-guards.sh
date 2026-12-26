#!/bin/sh
# Negative and good-input cases for the guards in test-golden-matching.sh.
# Copies the script and its test files into a temporary folder.
# The input and flag cases pass an empty parent-dir and stop before Maven.
# The report row cases use stand-in mvn and java tools and a temporary git repo.
set -eu
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_COMMON_DIR GIT_OBJECT_DIRECTORY

here=$(cd "$(dirname "$0")" && pwd)
root=$(dirname "$here")
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

mkdir -p "$work/repo/scripts" "$work/repo/tests" "$work/empty"
cp "$here/test-golden-matching.sh" "$here/golden-maven.sh" "$work/repo/scripts/"
cp -R "$root/tests/golden-matching" "$work/repo/tests/"

input="$work/repo/tests/golden-matching/input"
cp "$input/hashes_002.csv" "$work/hashes_002.csv.orig"

reset_input() {
  rm -f "$input"/hashes_*.csv
  cp "$root/tests/golden-matching/input/hashes_001.csv" "$input/hashes_001.csv"
  cp "$work/hashes_002.csv.orig" "$input/hashes_002.csv"
}

failed=0
parent_dir="$work/empty"
run_case() {
  name=$1
  expected=$2
  shift 2

  set +e
  out=$("$@" "$work/repo/scripts/test-golden-matching.sh" "$parent_dir" 2>&1)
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

run_pass_case() {
  name=$1
  expected=$2
  shift 2

  set +e
  out=$("$@" "$work/repo/scripts/test-golden-matching.sh" "$parent_dir" 2>&1)
  rc=$?
  set -e

  if [ "$rc" -ne 0 ]; then
    echo "FAIL [$name]: expected exit 0, got $rc:"
    echo "$out"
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

run_case "golden-update-with-rules" "GOLDEN_UPDATE=1 with GOLDEN_RULES" env GOLDEN_UPDATE=1 GOLDEN_RULES=0

reset_input
run_case "good-input" "git archive of" env -u GOLDEN_UPDATE -u GOLDEN_RULES

reset_input
mv "$input/hashes_002.csv" "$input/hashes_003.csv"
run_case "renamed-003" "has a siteid other than"

reset_input
awk -F, 'BEGIN { OFS = "," } NR == 2 { $1 = "003" } { print }' "$work/hashes_002.csv.orig" > "$input/hashes_002.csv"
run_case "line-2-siteid-003" "has a siteid other than"

reset_input
awk -F, 'BEGIN { OFS = "," } NR == 300 { $1 = "003" } { print }' "$work/hashes_002.csv.orig" > "$input/hashes_002.csv"
run_case "line-300-siteid-003" "has a siteid other than"

reset_input
mv "$input/hashes_002.csv" "$input/hashes_2.csv"
run_case "renamed-2" "has a siteid other than"

# The report data-row check comes after Maven and linkja-matching run.
# Set up a minimal linkja-matching git repo and stand-in mvn and java tools.
reset_input
parent_dir="$work/parent"
mkdir -p "$parent_dir/linkja-matching/src/main/resources" "$work/bin"
: > "$parent_dir/linkja-matching/src/main/resources/GlobalMatchDDL-v2.txt"
git -C "$parent_dir/linkja-matching" init -q
git -C "$parent_dir/linkja-matching" add src/main/resources/GlobalMatchDDL-v2.txt
git -C "$parent_dir/linkja-matching" -c user.name=test -c user.email=test@example.com commit -q -m "init"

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
mkdir -p target
: > target/fake-jar-with-dependencies.jar
SH
cat > "$work/bin/java" <<'SH'
#!/bin/sh
set -eu
run_dir=""
mode=""
while [ $# -gt 0 ]; do
  case "$1" in
    --directory)
      run_dir=$2
      shift 2
      ;;
    --match)
      mode=match
      shift
      ;;
    --report)
      mode=report
      shift
      ;;
    *)
      shift
      ;;
  esac
done
case "$mode" in
  match)
    printf '    Match Rule 0 hash1 records processed: 1  matches found: 1\n'
    ;;
  report)
    cp "$REPORT_FILE" "$run_dir/data/output/report1-All-20260101.txt"
    ;;
esac
SH
chmod +x "$work/bin/mvn" "$work/bin/java"
PATH="$work/bin:$PATH"

report_file="$work/report-case.txt"

: > "$report_file"
run_case "empty-report" "wrote a report with no data rows" env -u GOLDEN_UPDATE -u GOLDEN_RULES REPORT_FILE="$report_file"

printf 'siteId,projectId,pathash,globalId\n' > "$report_file"
run_case "header-only-report" "wrote a report with no data rows" env -u GOLDEN_UPDATE -u GOLDEN_RULES REPORT_FILE="$report_file"
run_case "header-only-update" "wrote a report with no data rows" env -u GOLDEN_RULES GOLDEN_UPDATE=1 REPORT_FILE="$report_file"

printf 'siteId,projectId,pathash,globalId\n\n' > "$report_file"
run_case "header-and-blank-line" "wrote a report with no data rows" env -u GOLDEN_RULES GOLDEN_UPDATE=1 REPORT_FILE="$report_file"

printf 'siteId,projectId,pathash,globalId\r\n\r\n' > "$report_file"
run_case "header-and-crlf-blank" "wrote a report with no data rows" env -u GOLDEN_RULES GOLDEN_UPDATE=1 REPORT_FILE="$report_file"

printf 'siteId,projectId,pathash,globalId\n001,Test Project,ABC,200\n' > "$report_file"
run_pass_case "one-data-row-update" "Wrote the expected files" env -u GOLDEN_RULES GOLDEN_UPDATE=1 REPORT_FILE="$report_file"

printf 'siteId,projectId,pathash,globalId\n001,Test Project,ABC,200' > "$report_file"
run_pass_case "one-data-row-no-newline-update" "Wrote the expected files" env -u GOLDEN_RULES GOLDEN_UPDATE=1 REPORT_FILE="$report_file"

mvn_count="$work/mvn-count"
mvn_log="$work/mvn-log"
msg_503_39='[ERROR] Could not transfer artifact org.linkja:linkja-core:pom:1.1.0 from/to linkja-mvn-repo (https://raw.githubusercontent.com/MRAIA-ORG/linkja-mvn-repo/master): status code: 503, reason phrase: Backend.max_conn reached (503)'
msg_503_310='[ERROR] Could not transfer artifact org.example:fake503:pom:1.0 from/to central (http://127.0.0.1:8000/repo): HTTP Status: 503'
args_try1='-B -q package -DskipTests'
args_retry='-B -q -U package -DskipTests'

run_mvn_case() {
  name=$1
  want_rc=$2
  expected=$3
  fail_until=$4
  fail_msg=$5
  want_calls=$6
  want_args=$7

  rm -f "$mvn_count" "$mvn_log"
  set +e
  out=$(env -u GOLDEN_RULES GOLDEN_UPDATE=1 GOLDEN_MVN_RETRY_DELAY=0 \
    REPORT_FILE="$report_file" MVN_COUNT_FILE="$mvn_count" MVN_LOG="$mvn_log" \
    MVN_FAIL_UNTIL="$fail_until" MVN_FAIL_MSG="$fail_msg" \
    "$work/repo/scripts/test-golden-matching.sh" "$parent_dir" 2>&1)
  rc=$?
  set -e

  if [ "$want_rc" = "0" ] && [ "$rc" -ne 0 ]; then
    echo "FAIL [$name]: expected exit 0, got $rc:"
    echo "$out"
    failed=1
    return
  fi
  if [ "$want_rc" != "0" ] && [ "$rc" -eq 0 ]; then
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

run_mvn_case "mvn-503-39-recovers-on-try-3" 0 "Wrote the expected files" 2 "$msg_503_39" 3 \
  "$(printf '%s\n%s\n%s' "$args_try1" "$args_retry" "$args_retry")"
run_mvn_case "mvn-503-310-recovers-on-try-3" 0 "Wrote the expected files" 2 "$msg_503_310" 3 \
  "$(printf '%s\n%s\n%s' "$args_try1" "$args_retry" "$args_retry")"
run_mvn_case "mvn-non-503-no-retry" 1 "[ERROR] COMPILATION ERROR" 3 "[ERROR] COMPILATION ERROR" 1 "$args_try1"
run_mvn_case "mvn-503-exhausts-retries" 1 "status code: 503" 5 "$msg_503_39" 3 \
  "$(printf '%s\n%s\n%s' "$args_try1" "$args_retry" "$args_retry")"

[ "$failed" -eq 0 ]
