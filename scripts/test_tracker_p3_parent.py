#!/usr/bin/env python3
"""Offline tests for keeping non-P3 slice children under P3 parents.

Run: python3 scripts/test_tracker_p3_parent.py
Covers issue #227 (N6: parent_issue_url check, cached/uncached lookup,
repo + number identity, HTTP 404/410 warning, layer state/counts/order).
The linux job of .github/workflows/ci.yml runs this file.
"""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tracker_test_helpers import no_process, run, tree  # noqa: E402
import tracker_plan  # noqa: E402
import tracker_sync  # noqa: E402

subprocess.run = no_process  # keep real gh calls blocked even if helper setup changes


def closed_work_tree():
    """Tracker #1, open layer #2, closed ticket #3 under layer #2."""
    hub = tree()
    hub.issues[("o/r", 3)]["state"] = "closed"
    return hub


def assert_layer(hub, state, counts, order):
    assert hub.issues[("o/r", 2)]["state"] == state, hub.issues[("o/r", 2)]
    assert run(hub, "--counts") == (0, f"Layer: Core: {counts}\n")
    assert run(hub, "--order") == (0, order)


def test_row_requests_parent_issue_url():
    assert "parent_issue_url" in tracker_sync.ROW, tracker_sync.ROW
    hub = closed_work_tree()
    hub.add(4, "P3")
    hub.add(5, "slice:core", parent=4)
    without_field = hub("repos/o/r/issues?labels=slice:core&state=all", "--jq", "{number}")
    assert "parent_issue_url" not in without_field, without_field
    with_field = hub("repos/o/r/issues?labels=slice:core&state=all", "--jq", tracker_sync.ROW)
    assert "https://api.github.com/repos/o/r/issues/4" in with_field, with_field


def test_child_under_unlinked_p3_parent_in_loaded_list_stays_put():
    hub = closed_work_tree()
    hub.add(4, "slice:core", "P3", parent=2)
    hub.add(5, "slice:core", "P1", parent=4)
    code, out = run(hub, "--sync", "--dry-run")
    assert code == 0 and hub.writes == [], (code, out, hub.writes)
    assert "#5 kept under P3 parent #4 (not moved to #2)." in out and "moves #5" not in out, out

    code, out = run(hub, "--sync", "--apply")
    assert code == 0 and "#5 kept under P3 parent #4 (not moved to #2)." in out, (code, out)
    assert hub.kids(4) == [5] and hub.kids(2) == [3], hub.subs
    assert ("o/r", 4) not in hub.issue_reads, hub.issue_reads
    assert_layer(hub, "closed", "1 of 1 closed", "\n")


def test_child_under_p3_parent_without_slice_uses_cached_lookup():
    for parent_state in ("open", "closed"):
        hub = closed_work_tree()
        hub.add(4, "P3", parent=2, state=parent_state)
        hub.add(5, "slice:core", "P1", parent=4)
        hub.add(6, "slice:core", "P2", parent=4)
        code, out = run(hub, "--sync", "--apply")
        assert code == 0, (parent_state, code, out)
        assert "#5 kept under P3 parent #4 (not moved to #2)." in out, (parent_state, out)
        assert "#6 kept under P3 parent #4 (not moved to #2)." in out, (parent_state, out)
        assert hub.kids(4) == [5, 6] and hub.kids(2) == [3], (parent_state, hub.subs)
        assert hub.issue_reads.count(("o/r", 4)) == 1, (parent_state, hub.issue_reads)
        assert_layer(hub, "closed", "1 of 1 closed", "\n")


def test_child_under_already_unlinked_p3_parent_stays_put():
    hub = closed_work_tree()
    hub.add(4, "P3")
    hub.add(5, "slice:core", "P1", parent=4)
    code, out = run(hub, "--sync", "--apply")
    assert code == 0 and "#5 kept under P3 parent #4 (not moved to #2)." in out, (code, out)
    assert hub.kids(4) == [5] and hub.kids(2) == [3], hub.subs
    assert_layer(hub, "closed", "1 of 1 closed", "\n")


def test_child_under_closed_non_p3_work_ticket_moves_to_layer():
    hub = closed_work_tree()
    hub.issues[("o/r", 2)]["state"] = "closed"
    hub.add(4, state="closed")
    hub.add(5, "slice:core", parent=4)
    code, out = run(hub, "--sync", "--apply")
    assert code == 0 and "kept under P3 parent" not in out, (code, out)
    assert hub.kids(4) == [] and hub.kids(2) == [3, 5], hub.subs
    assert hub.issue_reads.count(("o/r", 4)) == 1, hub.issue_reads
    assert_layer(hub, "open", "1 of 2 closed", "5\n")

    hub = closed_work_tree()
    hub.issues[("o/r", 2)]["state"] = "closed"
    hub.add(4, "slice:core", parent=2, state="closed")
    hub.add(5, "slice:core", parent=4)
    code, out = run(hub, "--sync", "--apply")
    assert code == 0 and "kept under P3 parent" not in out, (code, out)
    assert hub.kids(4) == [] and hub.kids(2) == [3, 4, 5], hub.subs
    assert ("o/r", 4) not in hub.issue_reads, hub.issue_reads
    assert_layer(hub, "open", "2 of 3 closed", "5\n")


def test_parent_is_identified_by_repo_and_number():
    hub = closed_work_tree()
    hub.add(4, "slice:core", "P3")  # local #4 is P3
    hub.add(4, repo="o/other")      # other repo #4 is NOT P3
    hub.add(5, "slice:core", parent=("o/other", 4))
    code, out = run(hub, "--sync", "--apply")
    assert code == 0 and hub.kids(2) == [3, 5], (code, out, hub.subs)
    assert_layer(hub, "open", "1 of 2 closed", "5\n")

    hub = closed_work_tree()
    hub.add(4, "slice:core", parent=2, state="closed")  # local #4 is NOT P3
    hub.add(4, "P3", repo="o/other")                    # other repo #4 IS P3
    hub.add(5, "slice:core", parent=("o/other", 4))
    code, out = run(hub, "--sync", "--apply")
    assert code == 0 and "#5 kept under P3 parent o/other#4 (not moved to #2)." in out, (code, out)
    assert hub.kids(4, repo="o/other") == [5] and 5 not in hub.kids(2), hub.subs
    assert_layer(hub, "closed", "2 of 2 closed", "\n")


def test_unreadable_parent_404_and_410_keeps_child_and_warns():
    hub = closed_work_tree()
    hub.add(5, "slice:core", parent=("o/private", 99))
    code, out = run(hub, "--sync", "--apply")
    assert code == 0 and "could not read parent o/private#99" in out, (code, out)
    assert hub.kids(99, repo="o/private") == [5] and hub.kids(2) == [3], hub.subs

    hub = closed_work_tree()
    hub.gone.add(("o/r", 99))
    hub.add(5, "slice:core", parent=99)
    code, out = run(hub, "--sync", "--apply")
    assert code == 0 and "could not read parent #99" in out, (code, out)
    assert hub.kids(99) == [5] and hub.kids(2) == [3], hub.subs

    hub = closed_work_tree()
    hub.broken.add(("o/r", 99))
    hub.add(5, "slice:core", parent=99)
    hub.add(6, "slice:core")
    code, out = run(hub, "--sync", "--apply")
    assert code == 1 and "HTTP 502" in out and hub.writes == [], (code, out, hub.writes)


def test_sync_plan_callback_direct_cached_and_uncached():
    lookups = []

    def lookup(parent_repo, parent_num):
        lookups.append((parent_repo, parent_num))
        return {"number": parent_num, "labels": ["P3"]} if parent_num == 8 else None

    issues = [
        {"number": 4, "id": 9004, "state": "open", "title": "P3", "labels": ["slice:core", "P3"]},
        {"number": 5, "id": 9005, "state": "open", "title": "C1", "labels": ["slice:core"],
         "parent_issue_url": "https://api.github.com/repos/o/r/issues/4"},
        {"number": 6, "id": 9006, "state": "open", "title": "C2", "labels": ["slice:core"],
         "parent_issue_url": "https://api.github.com/repos/o/r/issues/8"},
        {"number": 7, "id": 9007, "state": "open", "title": "C3", "labels": ["slice:core"],
         "parent_issue_url": "https://api.github.com/repos/o/r/issues/8"},
    ]
    calls, warnings = tracker_plan.sync_plan(
        issues, {1: [], 2: []}, {"slice:core": 2}, {2: "open"}, 1,
        {"slice:core": "Layer: Core"}, repo="o/r", parent_lookup=lookup)
    assert calls == [], calls
    assert lookups == [("o/r", 8)], lookups
    assert any("#5 kept under P3 parent #4" in w for w in warnings), warnings
    assert any("#6 kept under P3 parent #8" in w for w in warnings), warnings
    assert any("#7 kept under P3 parent #8" in w for w in warnings), warnings


def test_pin_depth_two_child_under_non_p3_middle_parent_moves_to_layer():
    hub = closed_work_tree()
    hub.add(4, "P3", parent=2)
    hub.add(7, "slice:core", parent=4)
    hub.add(5, "slice:core", parent=7)
    code, out = run(hub, "--sync", "--apply")
    assert code == 0 and "#7 kept under P3 parent #4 (not moved to #2)." in out, (code, out)
    assert hub.kids(4) == [7] and hub.kids(7) == [] and hub.kids(2) == [3, 5], hub.subs


def test_closed_child_under_p3_parent_stays_put_silently():
    hub = closed_work_tree()
    hub.issues[("o/r", 2)]["state"] = "closed"
    hub.add(4, "P3")
    hub.add(5, "slice:core", parent=4, state="closed")
    code, out = run(hub, "--sync", "--apply")
    assert code == 0 and hub.writes == [], (code, out, hub.writes)
    assert "kept under P3 parent" not in out and "#5" not in out, out
    assert hub.kids(4) == [5] and hub.kids(2) == [3], hub.subs
    assert_layer(hub, "closed", "1 of 1 closed", "\n")

    hub.add(6, "slice:core", parent=4, state="open")
    code, out = run(hub, "--sync", "--apply")
    assert code == 0 and hub.writes == [], (code, out, hub.writes)
    assert "#6 kept under P3 parent #4 (not moved to #2)." in out, out
    assert "#5 kept under P3 parent" not in out, out
    assert hub.kids(4) == [5, 6] and hub.kids(2) == [3], hub.subs
    assert_layer(hub, "closed", "1 of 1 closed", "\n")


def test_malformed_parent_issue_url_skips_with_warning():
    lookups = []
    bad_url = "https://example.invalid/not-an-issue"
    issues = [
        {"number": 5, "id": 9005, "state": "open", "title": "C1", "labels": ["slice:core"],
         "parent_issue_url": bad_url},
    ]
    calls, warnings = tracker_plan.sync_plan(
        issues, {1: [], 2: []}, {"slice:core": 2}, {2: "open"}, 1,
        {"slice:core": "Layer: Core"}, repo="o/r",
        parent_lookup=lambda r, n: lookups.append((r, n)))
    assert calls == [] and lookups == [], (calls, lookups)
    assert warnings == [f"#5 skipped: could not read parent {bad_url} (not moved to #2)."], warnings


def test_missing_parent_lookup_skips_uncached_parent_with_warning():
    issues = [
        {"number": 5, "id": 9005, "state": "open", "title": "C1", "labels": ["slice:core"],
         "parent_issue_url": "https://api.github.com/repos/o/r/issues/8"},
    ]
    calls, warnings = tracker_plan.sync_plan(
        issues, {1: [], 2: []}, {"slice:core": 2}, {2: "open"}, 1,
        {"slice:core": "Layer: Core"}, repo="o/r", parent_lookup=None)
    assert calls == [], calls
    assert warnings == ["#5 skipped: could not read parent #8 (not moved to #2)."], warnings


def main():
    failed = []
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            try:
                test()
            except Exception as err:  # report every case, then fail
                failed.append(name)
                print(f"FAIL {name}: {type(err).__name__}: {str(err)[:600]}")
    if failed:
        sys.exit(1)
    print("ok: test_tracker_p3_parent")


if __name__ == "__main__":
    main()
