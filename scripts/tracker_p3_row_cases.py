"""Offline edge-case row tests imported and run by test_tracker_p3_rows.py.

Covers issues #232, #245, and later tracker Markdown scanner fixes.
"""
import tracker_p3
from tracker_test_helpers import kept, run, tree


def nested_tree(body, *p3_numbers, waiting=False):
    hub = tree(body)
    for number in p3_numbers:
        hub.add(number, "P3")
    if waiting:
        hub.add(4, "slice:core")  # unlinked work that --sync --apply must still move
    return hub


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


# --- Issue #249: table headers under setext heading underlines ---

def test_249_table_headers_under_setext_underlines_stay_uncut():
    for sep in ("---", "--", "-", "- - -"):
        body = f"- #10\n| Ticket |\n{sep}\n| #15 |\n|---|"
        hub = nested_tree(body, 10, 15)
        code, out = run(hub, "--p3", "--apply")
        assert code == 1 and hub.issues[("o/r", 1)]["body"] == f"| Ticket |\n{sep}\n| #15 |\n|---|", (sep, code, out)
        assert "Edit it by hand: | #15 |" in out, (sep, out)

    for sep in ("---", "--", "- - -"):
        code, out = kept(f"| Ticket |\n{sep}\n    | #15 |", 15)
        assert code == 1 and "Edit it by hand:     | #15 |" in out, (sep, code, out)

    for body in ("| Ticket |\n---\n| #15 |\n|---|", "> | Ticket |\n| #15 |\n> ---"):
        code, out = kept(body, 15)
        assert code == 1 and "Edit it by hand: | #15 |" in out, (body, code, out)

    hub = nested_tree("| #15 |\n    | #14 |", 14, 15)
    code, out = run(hub, "--p3", "--apply")
    assert code == 1 and hub.issues[("o/r", 1)]["body"] == "    | #14 |" and "Edit it by hand:     | #14 |" in out, (code, out)

    for body, want, p3s in (
        ("| Ticket |\n|---|\n| #15 |", "| Ticket |\n|---|", (15,)),
        ("Ticket | What\n---|---\n#15 | Issue 15", "Ticket | What\n---|---", (15,)),
        ("| a |\n|---|\n- #10\n| #15 |\n  |---|", "| a |\n|---|\n  |---|", (10, 15)),
        ("- a\n\n| #15 |\n    | #14 |", "- a\n", (14, 15)),
    ):
        hub = nested_tree(body, *p3s)
        code, out = run(hub, "--p3", "--apply")
        assert code == 0 and hub.issues[("o/r", 1)]["body"] == want, (body, code, out)


# --- Issue #250: indented bullets after paragraphs and quoted lazy lines ---

def test_250_indented_bullets_after_paragraphs_and_quoted_lazy_lines():
    f = "```"
    for body, row in (
        ("text\n    - #10", "    - #10"),
        ("text\n\t- #10", "\t- #10"),
        ("text\n    1. #10", "    1. #10"),
        ("text\n    | #10 |", "    | #10 |"),
        (f"> text\n    {f}\n    - #10", "    - #10"),
        (f"> - text\n    {f}\n    - #10", "    - #10"),
        ("> text\n    - #10", "    - #10"),
        ("> - text\n    - #10", "    - #10"),
        ("- text\n      - #10", "      - #10"),
        ("Example:\n\n    - #10", "    - #10"),
        ("  - #10\n\t- #3", "  - #10"),
    ):
        code, out = kept(body)
        assert code == 1 and f"Edit it by hand: {row}" in out, (body, code, out)

    for body, want, row, p3s in (
        ("text\n    - #10\n\n- #10", "text\n    - #10\n", "    - #10", (10,)),
        ("| #15 |\n    - #14", "    - #14", "    - #14", (14, 15)),
    ):
        hub = nested_tree(body, *p3s)
        code, out = run(hub, "--p3", "--apply")
        assert code == 1 and hub.issues[("o/r", 1)]["body"] == want, (body, code, out)
        assert "P3 read-back: 1 unlinked" in out and f"Edit it by hand: {row}" in out, (body, out)

    for body, want, p3s in (
        ("- text\n    - #10", "- text", (10,)),
        ("- a\n\n| #15 |\n    - #14", "- a\n", (14, 15)),
        ("  - #100\n\t- #101\n  - #102", "", (100, 101, 102)),
    ):
        hub = nested_tree(body, *p3s)
        code, out = run(hub, "--p3", "--apply")
        assert code == 0 and hub.issues[("o/r", 1)]["body"] == want, (body, code, out)

    code, out = kept("text\n    see #10")
    assert code == 0 and "holds no P3 work" in out, (code, out)


# --- Issue #255: non-1 ordered items after paragraphs and spaced dividers ---

def test_255_non_one_ordered_items_after_paragraphs_stay_uncut():
    for body, row, extra in (
        ("text\n2. #10", "2. #10", ()),
        ("text\n  2. #10", "  2. #10", ()),
        ("text\n2) #10", "2) #10", ()),
        ("text\n0. #10", "0. #10", ()),
        ("- a\n  \t2. #10\n    - #3", "  \t2. #10", ()),
        ("- text\n  2. #10", "  2. #10", ()),
        ("> text\n> 2. #10", "> 2. #10", ()),
        ("1234567890. #10", "1234567890. #10", ()),
        ("- #10\n1234567890. #3", "- #10", ()),
        ("| #3 |\n2. #14", "2. #14", (14,)),
        ("- #10\n  2. #14", "  2. #14", (14,)),
    ):
        code, out = kept(body, *extra)
        assert code == 1 and f"Edit it by hand: {row}" in out, (body, code, out)
        if body == "- #10\n  2. #14":
            assert "Edit it by hand: - #10" in out, (body, code, out)

    hub = nested_tree("text\n2. #10\n\n- #10", 10)
    code, out = run(hub, "--p3", "--apply")
    assert code == 1 and hub.issues[("o/r", 1)]["body"] == "text\n2. #10\n", (code, out)
    assert "P3 read-back: 1 unlinked" in out and "Edit it by hand: 2. #10" in out, out

    for body, want, p3s in (
        ("text\n1. #10", "text", (10,)),
        ("text\n  1. #10", "text", (10,)),
        ("text\n01. #10", "text", (10,)),
        ("2. #10", "", (10,)),
        ("text\n\n2. #10", "text\n", (10,)),
        ("1. a\n2. #10", "1. a", (10,)),
        ("- text\n2. #10", "- text", (10,)),
        ("> text\n2. #10", "> text", (10,)),
        ("> text\n  2. #10", "> text", (10,)),
        ("- a\n\n  \t2. #10\n    - #3", "- a\n\n    - #3", (10,)),
        ("| #15 |\n2. #14", "", (14, 15)),
        ("- #10\n- - -", "- - -", (10,)),
        ("- #10\n* * *", "* * *", (10,)),
    ):
        hub = nested_tree(body, *p3s)
        code, out = run(hub, "--p3", "--apply")
        assert code == 0 and hub.issues[("o/r", 1)]["body"] == want, (body, code, out)
