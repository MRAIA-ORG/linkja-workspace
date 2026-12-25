#!/bin/sh
# Negative and good-input cases for the input and flag guards in test-golden-matching.sh.
# Copies the script and its test files into a temporary folder.
# Gives the script an empty parent-dir, so no case can reach the Maven build.
set -eu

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
run_case() {
  name=$1
  expected=$2
  shift 2

  set +e
  out=$("$@" "$work/repo/scripts/test-golden-matching.sh" "$work/empty" 2>&1)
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

[ "$failed" -eq 0 ]
