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
from tracker_test_helpers import MAP, kept, run, tree  # noqa: E402
import tracker_p3  # noqa: E402

NO_BODY_MAP = "body: none\n" + MAP


def nested_tree(body, *p3_numbers, waiting=False):
    hub = tree(body)
    for number in p3_numbers:
        hub.add(number, "P3")
    if waiting:
        hub.add(4, "slice:core")  # unlinked work that --sync --apply must still move
    return hub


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


# --- Issue #232: fence, indented code, ref, link, and table edge cases ---

def test_232_list_marker_fences_protect_inner_lines_and_close_cleanly():
    for body in ("- ```\n  - #10\n  - #3\n  ```", "- ```\n  - #10\n  ```",
                 "1. ~~~\n   - #10\n   ~~~", "- - ```\n    - #10\n    ```",
                 "> - ```\n>   - #10\n>   ```",
                 "-     ```\n      - #10\n      ```"):
        code, out = kept(body)
        assert code == 0 and "holds no P3 work" in out, (body, code, out)

    for body, want in (
        ("- ```\n  - #10\n  - #3\n  ```\n\n- #10", "- ```\n  - #10\n  - #3\n  ```\n"),
        ("- ```\n  - #10\n- #12", "- ```\n  - #10"),
        ("-     ```\n\n- #10", "-     ```\n"),
    ):
        hub = nested_tree(body, 10, 12)
        code, out = run(hub, "--p3", "--apply")
        assert code == 0 and hub.issues[("o/r", 1)]["body"] == want, (body, code, out, hub.issues[("o/r", 1)])


def test_232_paired_indented_fences_and_nested_top_fences_stay_unchanged():
    for body in (
        "Example:\n\n    ```\n    - #10\n    - #3\n    ```",
        "Example:\n\n\t```\n\t- #10\n\t- #3\n\t```",
        "Example:\n\n    ```\n    > a quoted row\n    - #10\n    - #3\n    ```",
        "Example:\n\n    ```\n    >>>\n    - #10\n    - #3\n    ```",
        "Example:\n\n\t```\n\t> a quoted row\n\t- #10\n\t- #3\n\t```",
        "> Example:\n>\n>     ```\n>     > a quoted row\n>     - #10\n>     - #3\n>     ```",
        "```\n- Row format:\n    ```\n    #3\n    ```\n- #10\n- #3\n```",
        "```\n- Row format:\n\t```\n\t#3\n\t```\n- #10\n- #3\n```",
    ):
        code, out = kept(body)
        assert code == 0 and "holds no P3 work" in out, (body, code, out)


def test_232_lone_indented_fences_stop_at_dedent_and_do_not_hide_rows():
    for body, want in (
        ("    ```\n\n- #10", "    ```\n"),
        ("\t```\n\n- #10", "\t```\n"),
        ("    ~~~\n\n- #10", "    ~~~\n"),
        ("- a\n\npara\n\n    ```\n\n- #10", "- a\n\npara\n\n    ```\n"),
        (">     ```\n>     > a quoted row\n>     - #3\n>     ```\n- #10",
         ">     ```\n>     > a quoted row\n>     - #3\n>     ```"),
        ("text\n    ```\n\n- #10", "text\n    ```\n"),
    ):
        hub = nested_tree(body, 10)
        code, out = run(hub, "--p3", "--apply")
        assert code == 0 and hub.issues[("o/r", 1)]["body"] == want, (body, code, out, hub.issues[("o/r", 1)])


def test_232_lazy_continuation_preserves_list_context_for_fences():
    for body in ("- a\nlazy\n\n    ```\n  - #10\n  - #3\n    ```",
                 "- a\n  - b\n    - c\n    ```\n    - #10\n    - #3\n    ```"):
        code, out = kept(body)
        assert code == 0 and "holds no P3 work" in out, (body, code, out)

    code, out = kept("- #10\nlazy\n  ```\n\t```\n  ```\n\t- #10")
    assert code == 1 and "Edit it by hand: - #10" in out, (code, out)
    assert "\t- #10" not in out, out


def test_232_underscore_owner_refs_and_nested_link_brackets():
    assert tracker_p3.refs("_o/r#10 waits_", "o/r") == [("o/r", 10)]
    assert tracker_p3.refs("__o/r#10 waits__", "o/r") == [("o/r", 10)]
    assert tracker_p3.refs("_o/_r#10 waits_", "o/r") == [("o/_r", 10)]
    assert tracker_p3.refs("a_o/r#10", "o/r") == []
    assert tracker_p3.refs("_r#10", "o/r") == [("o/_r", 10)]

    for body in ("_o/r#10 waits_", "__o/r#10 waits__", "- _o/r#10 waits_",
                 "[[a [b]] c](https://github.com/o/r/issues/10)",
                 "[[a [b]] c](https://github.com/o/r/issues/10) later",
                 "[[[deep]] text](https://github.com/o/r/issues/10)",
                 r"[a \] b](https://github.com/o/r/issues/10)"):
        code, out = kept(body)
        assert code == 1 and f"Edit it by hand: {body}" in out, (body, code, out)

    code, out = kept("[[a [b]] c](https://example.com) later #10")
    assert code == 0 and "holds no P3 work" in out, (code, out)


def test_232_thematic_breaks_end_tables():
    for sep in ("***", "___", "_ _ _", "* * *", "---", "- - -"):
        code, out = kept(f"Ticket | What\n--- | ---\n#3 | keep\n{sep}\n#10 | Issue 10")
        assert code == 1 and "Edit it by hand: #10 | Issue 10" in out, (sep, code, out)

        code, out = kept(f"Ticket | What\n--- | ---\n#3 | keep\n{sep}\nother | #10")
        assert code == 0 and "holds no P3 work" in out, (sep, code, out)


# --- Loop 2 round 1 findings on container boundaries ---

def test_232_r1_quote_line_ends_outer_list():
    code, out = kept("- a\n\n> note\n\n  ```\n- #10\n- #3\n  ```")
    assert code == 0 and "holds no P3 work" in out, (code, out)

    hub = nested_tree("- a\n\n> note\n\n  ```\nx\n```\n\n- #10", 10)
    code, out = run(hub, "--p3", "--apply")
    assert code == 0 and hub.issues[("o/r", 1)]["body"] == "- a\n\n> note\n\n  ```\nx\n```\n", (
        code, out, hub.issues[("o/r", 1)])


def test_232_r1_non_paragraph_lines_do_not_allow_lazy_continuation():
    for body in (
        "- a\n\n      code\ntext\n  ```\n- #10\n- #3\n  ```",
        "- a\n  <!-- n -->\ntext\n  ```\n- #10\n- #3\n  ```",
        "- a\n  <!--\n  multi\n  -->\ntext\n  ```\n- #10\n- #3\n  ```",
        "- a\n  b\n  ===\ntext\n  ```\n- #10\n- #3\n  ```",
    ):
        code, out = kept(body)
        assert code == 0 and "holds no P3 work" in out, (body, code, out)


def test_232_r1_bare_list_marker_ends_at_blank_line():
    for marker in ("-", "*", "+", "1."):
        code, out = kept(f"{marker}\n\n  ```\n- #10\n- #3\n  ```")
        assert code == 0 and "holds no P3 work" in out, (marker, code, out)


def test_232_r1_consistent_quote_rule_for_indented_quoted_fences():
    for body in ("    > ```\n    > ```\n> - #10", "\t> ```\n\t> ```\n> - #10"):
        code, out = kept(body)
        assert code == 1 and "Edit it by hand: > - #10" in out, (body, code, out)

    for body in ("1. a\n\n    > ```\n    > - #10\n    > ```",
                 "1. a\n\n\t> ```\n\t> - #10\n\t> ```"):
        code, out = kept(body)
        assert code == 0 and "holds no P3 work" in out, (body, code, out)


# --- Loop 2 round 2 findings on quotes, wrapped/lazy lines, HTML, tabs, markers ---

def test_232_r2_indented_quoted_row_under_list_stays_hand_edit():
    code, out = kept("1. a\n\n    > - #10")
    assert code == 1 and "Edit it by hand:     > - #10" in out, (code, out)


def test_232_r2_wrapped_html_quote_tab_and_non_list_shapes_stay_unchanged():
    f = "```"
    for body in (
        f"- [ ] a\n      more\nlazy\n\n    {f}\n  - #10\n  - #3\n    {f}",
        f"- a\n  <details>\n  text\nmore\n  {f}\n- #10\n- #3\n  {f}",
        f"- a\n  > q\ntext\n\n    {f}\n  - #10\n  - #3\n    {f}",
        f"- a\n\n  \t{f}\n  - #10\n  - #3\n  \t{f}",
        f"text\n2. a\n\n   {f}\n- #10\n- #3\n   {f}",
        f"text\n-\n  {f}\n- #10\n- #3\n  {f}",
        f"<!--\n- a\n  -->\n\n  {f}\n- #10\n- #3\n  {f}",
        f"> - a\nlazy\n> {f}\n> - #10\n> {f}",
    ):
        code, out = kept(body)
        assert code == 0 and "holds no P3 work" in out, (body, code, out)


# --- Loop 2 round 3 findings on HTML block rows and type-7 tags ---

def test_232_r3_html_block_lines_stay_uncut_and_blank_line_ends_block():
    f = "```"
    rows = f"{f}\n- #10\n- #3\n{f}"
    for body in (f"<details>\n\nx\n\n</details>\n{rows}", f"<details>\n{rows}\n</details>"):
        code, out = kept(body)
        assert code == 1 and "Edit it by hand: - #10" in out, (body, code, out)

    hub = nested_tree("<details>\n\n- #10\n\n</details>", 10)
    code, out = run(hub, "--p3", "--apply")
    assert code == 0 and hub.issues[("o/r", 1)]["body"] == "<details>\n\n\n</details>", (
        code, out, hub.issues[("o/r", 1)])


def test_232_r3_type7_tags_and_html_end_rules_end_list_context():
    f = "```"
    item_end = f"\ntext\n  {f}\n- #10\n- #3\n  {f}"
    for body in (
        "- a\n\n  <br>" + item_end,
        '- a\n\n  <img src="x.png">' + item_end,
        "- a\n\n  </span>" + item_end,
        f"<pre>\n- a\n</pre>\n\n  {f}\n- #10\n- #3\n  {f}",
        f"<?\n- a\n?>\n\n  {f}\n- #10\n- #3\n  {f}",
        f"<!X\n- a\n>\n\n  {f}\n- #10\n- #3\n  {f}",
        f"<![CDATA[\n- a\n]]>\n\n  {f}\n- #10\n- #3\n  {f}",
    ):
        code, out = kept(body)
        assert code == 0 and "holds no P3 work" in out, (body, code, out)


def test_245_html_and_hand_protection_and_para_indented_fences():
    for body, want, row, p3s in (
        ("- #10\n|---|\n</sub>\n```\n- #11\n# h", "|---|\n</sub>\n```\n- #11\n# h", "- #11", (10, 11)),
        ("| #15 |\n    ```\n    - #14", "    ```\n    - #14", "    - #14", (14, 15))):
        code, out = run(hub := nested_tree(body, *p3s), "--p3", "--apply")
        assert code == 1 and hub.issues[("o/r", 1)]["body"] == want and f"Edit it by hand: {row}" in out, (code, out)
    for body, row in (("Example:\n    ```\n    - #10\n    - #3\n    ```", "    - #10"),
                      ("Example:\n\t```\n\t- #10\n\t- #3\n\t```", "\t- #10"), ("text\n\t```\n\t- #10", "\t- #10"),
                      ("text\n    ```\n    - #10", "    - #10"), ("text\n    ```\n\n    - #10", "    - #10")):
        code, out = kept(body)
        assert code == 1 and f"Edit it by hand: {row}" in out, (body, code, out)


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
print("ok: test_tracker_p3_rows")
