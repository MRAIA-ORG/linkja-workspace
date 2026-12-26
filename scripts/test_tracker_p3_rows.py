#!/usr/bin/env python3
"""Offline tests for nested P3 entries and extra row forms in tracker_p3.py.

Run: python3 scripts/test_tracker_p3_rows.py
Covers issues #148 (n1, N4, m2) and #232 (list-marker fences, indented code
fences, underscore owner refs, nested link brackets, and thematic table breaks)
plus pin tests. The linux job of .github/workflows/ci.yml runs this file.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tracker_test_helpers import MAP, kept, run  # noqa: E402
import tracker_p3  # noqa: E402
import tracker_p3_row_cases  # noqa: E402
from tracker_p3_row_cases import nested_tree  # noqa: E402

NO_BODY_MAP = "body: none\n" + MAP


# --- n1: nested P3 list entries (failing-first) ---

def test_n1_two_level_nested_p3_list_cuts_in_one_pass():
    body = "- #10\n  - #12\n- #3"
    hub = nested_tree(body, 10, 12)
    code, out = run(hub, "--p3", "--dry-run")
    assert code == 0 and hub.writes == [], (code, out, hub.writes)
    assert "P3 would unlink: #10" in out and "P3 would unlink: #12" in out, out
    assert "P3 dry run: 2 to unlink" in out, out

    hub = nested_tree(body, 10, 12)
    code, out = run(hub, "--p3", "--apply")
    patches = [w for w in hub.writes if w[0] == "PATCH"]
    assert code == 0 and "P3 read-back: 2 unlinked" in out, (code, out)
    assert hub.issues[("o/r", 1)]["body"] == "- #3" and len(patches) == 1, (hub.issues[("o/r", 1)], patches)

    hub = nested_tree(body, 10, 12, waiting=True)
    code, out = run(hub, "--sync", "--apply", map_text=NO_BODY_MAP)
    assert code == 0 and "P3 read-back: 2 unlinked" in out, (code, out)
    assert hub.issues[("o/r", 1)]["body"] == "- #3" and 4 in hub.kids(2), (hub.issues[("o/r", 1)], hub.subs)


def test_n1_three_level_nested_p3_list_cuts_in_one_pass():
    body = "- #10\n  - #12\n    - #13\n- #3"
    hub = nested_tree(body, 10, 12, 13)
    code, out = run(hub, "--p3", "--dry-run")
    assert code == 0 and hub.writes == [] and "P3 dry run: 3 to unlink" in out, (code, out)

    hub = nested_tree(body, 10, 12, 13)
    code, out = run(hub, "--p3", "--apply")
    patches = [w for w in hub.writes if w[0] == "PATCH"]
    assert code == 0 and "P3 read-back: 3 unlinked" in out, (code, out)
    assert hub.issues[("o/r", 1)]["body"] == "- #3" and len(patches) == 1, (hub.issues[("o/r", 1)], patches)

    hub = nested_tree(body, 10, 12, 13, waiting=True)
    code, out = run(hub, "--sync", "--apply", map_text=NO_BODY_MAP)
    assert code == 0 and "P3 read-back: 3 unlinked" in out, (code, out)
    assert hub.issues[("o/r", 1)]["body"] == "- #3" and 4 in hub.kids(2), (hub.issues[("o/r", 1)], hub.subs)


def test_n1_duplicate_nested_line_keeps_prose_copy():
    body = "- #10\n  - #12\n\n- #10\n  because it waits."
    hub = nested_tree(body, 10, 12)
    code, out = run(hub, "--p3", "--apply")
    assert code == 1 and "P3 read-back: 2 unlinked" in out, (code, out)
    assert hub.issues[("o/r", 1)]["body"] == "\n- #10\n  because it waits.", hub.issues[("o/r", 1)]
    assert "Edit it by hand: - #10" in out, out


# --- N4 and m2: extra row forms and shorthand refs (failing-first) ---

def test_n4_pipeless_table_header_row_is_flagged_and_not_cut():
    for body, row in (("#10 | Issue 10\n--- | ---\n#3 | keep", "#10 | Issue 10"),
                      ("Ticket | #10\n--- | ---\n#3 | keep", "Ticket | #10")):
        code, out = kept(body)
        assert code == 1 and f"Edit it by hand: {row}" in out, (body, code, out)


def test_n4_pipeless_table_data_rows_cut_pure_p3_and_flag_mixed():
    body = "Ticket | What\n--- | ---\n#10 | Issue 10\nother | #10\n#3 | keep"
    hub = nested_tree(body, 10)
    code, out = run(hub, "--p3", "--apply")
    assert code == 1 and "P3 read-back: 1 unlinked" in out, (code, out)
    assert hub.issues[("o/r", 1)]["body"] == "Ticket | What\n--- | ---\nother | #10\n#3 | keep", out
    assert "Edit it by hand: other | #10" in out, out

    pure = "Ticket | What\n--- | ---\n#10 | Issue 10\n#3 | keep"
    hub = nested_tree(pure, 10)
    code, out = run(hub, "--p3", "--apply")
    assert code == 0 and "P3 read-back: 1 unlinked" in out, (code, out)
    assert hub.issues[("o/r", 1)]["body"] == "Ticket | What\n--- | ---\n#3 | keep", out

    code, out = kept("a | b\n--|--\njust text\nother | #10")
    assert code == 1 and "Edit it by hand: other | #10" in out, (code, out)

    nested = "- a\n  - b\n\n    T | W\n    --|--\n    other | #10"
    code, out = kept(nested)
    assert code == 1 and "Edit it by hand:     other | #10" in out, (code, out)


def test_n4_blockquoted_rows_are_flagged_and_not_cut():
    for body, row in (("> - #10", "> - #10"), ("> | #10 |", "> | #10 |"),
                      (">> - #10", ">> - #10"),
                      ("> T | W\n> --|--\n> other | #10", "> other | #10"),
                      ("> Ticket | #10\n> --- | ---\n> #3 | keep", "> Ticket | #10"),
                      ("> Ticket | What\n> --- | ---\n> #10 | Issue 10", "> #10 | Issue 10")):
        code, out = kept(body)
        assert code == 1 and f"Edit it by hand: {row}" in out, (body, code, out)


def test_m2_line_start_issue_links_are_flagged_and_not_cut():
    for body in ("[the nit](https://github.com/o/r/issues/10)",
                 "[the nit](https://github.com/o/r/issues/10) later",
                 "[[macOS] build fails](https://github.com/o/r/issues/10)",
                 "[fix a[0] read](https://github.com/o/r/issues/10)"):
        code, out = kept(body)
        assert code == 1 and f"Edit it by hand: {body}" in out, (body, code, out)


def test_m2_line_start_emphasis_refs_are_flagged_and_not_cut():
    for body in ("**#10**", "**#10** later", "_#10_", "_#10_ later",
                 "__#10__", "__#10__ later", "_o/r#10_ later"):
        code, out = kept(body)
        assert code == 1 and f"Edit it by hand: {body}" in out, (body, code, out)


def test_m2_gh_shorthand_and_underscore_list_items():
    for body in ("- GH-10", "- gh-10", "- _#10_", "- __#10__",
                 "- _r#10_", "- __o/r#10__ open"):
        hub = nested_tree(body, 10)
        code, out = run(hub, "--p3", "--apply")
        assert code == 0 and hub.issues[("o/r", 1)]["body"] == "", (body, code, out)
    assert tracker_p3.refs("__linkja-workspace#10__", "o/r") == [("o/linkja-workspace", 10)]
    assert tracker_p3.refs("_r#10", "o/r") == [("o/_r", 10)]
    code, out = kept("- GH-10 blocks #3")
    assert code == 1 and "Edit it by hand: - GH-10 blocks #3" in out, (code, out)


# --- Pin tests (already working or out of scope on master) ---

def test_pin_p3_parent_with_non_p3_child_or_prose_stays_uncut():
    for body, row in (("- #10\n  - #3", "- #10"),
                      ("- #10\n  because sites hold old files.", "- #10"),
                      ("| #10 |\n:--", "| #10 |"),
                      ("| #10 |\n:-:", "| #10 |"),
                      ("| #10 |\n---", "| #10 |"),
                      ("    Ticket | What\n    --- | ---\n    #10 | Issue 10", "    #10 | Issue 10")):
        code, out = kept(body)
        assert code == 1 and f"Edit it by hand: {row}" in out, (body, code, out)
    hub = nested_tree("- #10\n  - #12\n  - #3", 10, 12)
    code, out = run(hub, "--p3", "--apply")
    assert code == 1 and hub.issues[("o/r", 1)]["body"] == "- #10\n  - #3", (code, out)


def test_pin_fenced_code_inside_nested_list_is_untouched():
    for body in ("- a\n  - b\n\n    ```\n    - #10\n    - #3\n    ```",
                 "- a\n  - b\n\n\t~~~\n\t- #10\n\t| #10 |\n\t~~~"):
        code, out = kept(body)
        assert code == 0 and "holds no P3 work" in out, (body, code, out)


def test_pin_bold_list_item_is_still_cut():
    hub = nested_tree("- **#10**", 10)
    code, out = run(hub, "--p3", "--apply")
    assert code == 0 and hub.issues[("o/r", 1)]["body"] == "", (code, out)


def test_pin_same_repo_short_ref_works():
    assert tracker_p3.refs("- linkja-workspace#10", "MRAIA-ORG/linkja-workspace") == [
        ("MRAIA-ORG/linkja-workspace", 10)]
    assert tracker_p3.refs("repo_#10", "o/r") == [("o/repo_", 10)]
    hub = nested_tree("- r#10", 10)
    code, out = run(hub, "--p3", "--apply")
    assert code == 0 and hub.issues[("o/r", 1)]["body"] == "", (code, out)


def test_pin_out_of_scope_forms_stay_unchanged():
    for body in ("Later: #10", "o/r/issues/10", "- o/r/issues/10", "<li>#10</li>",
                 "```\n- #10", "> ```\n> - #10\n> ```",
                 "[Note](https://example.com) later #10",
                 "Topic | Note\n---\nother | #10"):
        code, out = kept(body)
        assert code == 0 and "holds no P3 work" in out, (body, code, out)


extra_tests = [(n, fn) for n, fn in vars(tracker_p3_row_cases).items() if n.startswith("test_")]
assert extra_tests, "tracker_p3_row_cases exported no tests"
tests = [(n, fn) for n, fn in list(globals().items()) if n.startswith("test_")] + extra_tests
failed = []
for name, test in tests:
    try:
        test()
    except Exception as err:  # report every case, then fail
        failed.append(name)
        print(f"FAIL {name}: {type(err).__name__}: {str(err)[:600]}")
if failed:
    sys.exit(1)
print("ok: test_tracker_p3_rows")
