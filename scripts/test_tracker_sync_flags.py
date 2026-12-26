#!/usr/bin/env python3
"""Offline tests for tracker_sync flags, split modules, and migrate exit codes.

Run: python3 scripts/test_tracker_sync_flags.py
Covers issue #226 (N5 help text, m1 refused-body exit code, config/plan split).
The linux job of .github/workflows/ci.yml runs this file.
"""
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tracker_test_helpers import (  # noqa: E402
    FakeGitHub, MAP, no_process, run, tree,
)
import tracker_sync  # noqa: E402

subprocess.run = no_process  # keep real gh calls blocked even if helper setup changes

NO_BODY_MAP = "body: none\n" + MAP


def flag_help(text):
    """Map each --flag in argparse --help output to its normalized help string."""
    sections, current, in_options = {}, None, False
    for line in text.splitlines():
        if line.rstrip() in ("options:", "optional arguments:"):
            in_options = True
            continue
        if not in_options:
            continue
        if line.startswith("  -"):
            parts = line.strip().split("  ", 1)
            current = parts[0].split()[0].rstrip(",")
            sections[current] = [parts[1].strip()] if len(parts) > 1 else []
        elif current and line.startswith("    "):
            sections[current].append(line.strip())
    return {
        key: re.sub(r"(?<=\w)-\s+(?=\w)", "-", " ".join(lines)).lower()
        for key, lines in sections.items()
    }


def test_real_process_block_is_active():
    assert subprocess.run is no_process
    try:
        subprocess.run(["gh", "--version"])
    except AssertionError as err:
        assert "started a process" in str(err), err
    else:
        raise AssertionError("subprocess.run must stay blocked")


def test_n5_help_explains_sync_migrate_dry_run_and_apply():
    code, out = run(FakeGitHub(), "--help")
    assert code == 0, (code, out)
    flags = flag_help(out)

    sync_help = flags["--sync"]
    for word in ("write", "move", "layer", "body", "body: none", "--dry-run"):
        assert word in sync_help, (word, sync_help)

    migrate_help = flags["--migrate"]
    assert migrate_help, "missing --migrate help text"
    for word in ("layer issue", "add", "label", "move", "body", "body: none", "--dry-run"):
        assert word in migrate_help, (word, migrate_help)
    assert "creates layers and labels" not in migrate_help, migrate_help

    dry_help = flags["--dry-run"]
    assert dry_help, "missing --dry-run help text"
    assert "write nothing" in dry_help or "writes nothing" in dry_help, dry_help

    apply_help = flags["--apply"]
    for word in ("unlink", "p3", "row", "read"):
        assert word in apply_help, (word, apply_help)


def test_m1_migrate_refused_body_exits_1_with_no_p3():
    body = "Hand-written tracker body without standard lines."
    for flag in ("--dry-run", "--apply"):
        hub = tree(body)
        code, out = run(hub, "--migrate", flag)
        assert code == 1, (flag, code, out)
        assert "The body was not written." in out, (flag, out)
        assert "holds no P3 work" in out, (flag, out)
        assert hub.issues[("o/r", 1)]["body"] == body, (flag, hub.issues[("o/r", 1)])
        assert hub.writes == [], (flag, hub.writes)

    for flag in ("--dry-run", "--apply"):
        hub = tree(body)
        code, out = run(hub, "--migrate", flag, map_text=NO_BODY_MAP)
        assert code == 0, (flag, code, out)
        assert hub.issues[("o/r", 1)]["body"] == body, (flag, hub.issues[("o/r", 1)])


def test_split_modules_reexported_in_tracker_sync():
    import tracker_config
    import tracker_plan

    config_names = (
        "DEFAULT_CONFIG", "TRACKER_LINE", "BODY_LINE", "HEADING_LINE",
        "EXEMPT_LINE", "EXEMPT_ITEM", "LAYER_LINE", "ACCEPTED",
        "load_config", "other_map_slices",
    )
    plan_names = (
        "SLICE", "slices_of", "one_per_title", "find_layers",
        "plan_layers", "parse_label_pairs", "add_call", "sync_plan", "unlabeled",
    )
    for name in config_names:
        assert getattr(tracker_sync, name) is getattr(tracker_config, name), name
    for name in plan_names:
        assert getattr(tracker_sync, name) is getattr(tracker_plan, name), name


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
    print("ok: test_tracker_sync_flags")


if __name__ == "__main__":
    main()
