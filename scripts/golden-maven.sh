# Shared Maven package helper with bounded retry for transient HTTP 503 errors.
# Sourced by test-golden-matching.sh and test-golden-hashing.sh after fail().
# shellcheck shell=sh

mvn_package() {
  mvn_dir=$1
  mvn_max=3
  mvn_delay=${GOLDEN_MVN_RETRY_DELAY:-2}
  case $mvn_delay in
    ''|*[!0-9]*) fail "GOLDEN_MVN_RETRY_DELAY '$mvn_delay' is not a non-negative integer" ;;
  esac
  # shellcheck disable=SC2154
  mvn_log="$work/mvn.log"
  mvn_try=1
  while [ "$mvn_try" -le "$mvn_max" ]; do
    mvn_rc=0
    if [ "$mvn_try" -eq 1 ]; then
      (cd "$mvn_dir" && mvn -B -q package -DskipTests) > "$mvn_log" 2>&1 || mvn_rc=$?
    else
      (cd "$mvn_dir" && mvn -B -q -U package -DskipTests) > "$mvn_log" 2>&1 || mvn_rc=$?
    fi
    if [ "$mvn_rc" -eq 0 ]; then
      [ ! -s "$mvn_log" ] || cat "$mvn_log"
      return 0
    fi
    if [ "$mvn_try" -lt "$mvn_max" ] &&
      grep -Eq '^\[ERROR\].*Could not transfer .*(status code: 503|HTTP Status: 503)' "$mvn_log"; then
      mvn_wait=$((mvn_delay * mvn_try))
      echo "WARNING: Maven package failed with HTTP 503 (try $mvn_try/$mvn_max). Retrying in ${mvn_wait}s." >&2
      [ "$mvn_wait" -eq 0 ] || sleep "$mvn_wait"
      mvn_try=$((mvn_try + 1))
      continue
    fi
    cat "$mvn_log" >&2
    return "$mvn_rc"
  done
}
