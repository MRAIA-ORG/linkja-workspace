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
cp "$here/test-golden-matching.sh" "$work/repo/scripts/"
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

[ "$failed" -eq 0 ]
