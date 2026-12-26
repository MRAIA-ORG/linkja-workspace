"""Keep a goal tracker issue in layers, one layer per slice: label.

The tracker (the top issue) has one layer issue per part as its direct
sub-issues, e.g. "Layer: Docs". Every work issue is a sub-issue of the layer
that matches its slice: label. The map file (default .github/tracker-layers.yml,
or --config) holds the tracker's issue number and maps each label to its layer
title. The script finds the layers at run time: the sub-issues of the tracker
with those titles.

--sync puts the whole tracker in order, whatever event started it, so an event
that GitHub drops costs nothing: the next run fixes it.
.github/workflows/tracker.yml, which is optional, runs it on five issue
events: opened, labeled, unlabeled, closed and reopened. Each run:

  - moves each issue with one slice: label under its layer,
  - keeps a direct child of a P3 parent with that parent, and keeps a child
    in place with a warning when its parent returns HTTP 404 or 410,
  - moves an issue with no slice: label out of its layer, back under the tracker,
  - skips an issue with two or more slice: labels, with a warning line,
  - closes each layer whose issues are all closed, and reopens it if not. A
    layer with no issue that is not P3 stays open: its work is not done.
  - never adds a P3 issue under the tracker (tracker_p3.py). It prints each P3
    sub-issue at any depth and each P3 body row, after the moves, so what a
    moved ticket brings with it is read too. --apply unlinks them, reads the
    tree back, and exits 1 if a P3 is still there. It also exits 1 while a row
    is left for a hand edit.
  - writes the tracker body when it differs from the ELI5 line then the goal
    line (tracker_progress.py): it cuts the bar block of older versions. It
    refuses a body with any other text, no ELI5 line or no goal line, and
    exits 1, so text nobody moved to docs/tracker.md is never cut. The moves
    above, the warnings and the list below still happen.

--order prints the open tickets in start order, one per line, and writes
nothing: layer order of the map file, then sub-issue order in each layer.
--counts prints "<layer title>: <closed> of <total> closed", one line per
layer, and writes nothing. Both read the layer issues, never the body.
  Layer issues (known by title) and the tracker itself are never moved.
  Before the migration (no layers under the tracker) it does nothing.

Then it lists each open issue of the repo that no tracker can see, one line
each: "#N has no slice: label (title)". It skips an issue with any slice:
label, the tracker, a layer (by title), and an issue with an exempt label:
tracker, or a label in the exempt: list of the map file. The list is a
warning and the exit code stays 0. With --strict the exit code is 1 while the
list has a line, so a CI step or a weekly check fails on it.

Stdlib and the gh CLI only. A copy of skills/goal-tracker/ of yw-workflow
(723f1d9), changed here since: P3 is checked after the moves, rows are cut
more narrowly, an empty layer stays open, children of a P3 parent stay under
that parent, map parsing lives in tracker_config.py, and pure sync planning
lives in tracker_plan.py. test_tracker_p3.py, test_tracker_p3_rows.py,
test_tracker_sync_flags.py, and test_tracker_p3_parent.py beside this file
check the P3 rules, write flags, migrate exit codes, and P3-parent handling.
The upstream sync test, test_tracker_sync.py, stays in the skill.
Run it from the repo root, so the default map file path resolves.

  python3 scripts/tracker_sync.py --sync --dry-run      # prints every API call, writes nothing
  python3 scripts/tracker_sync.py --sync                # writes sync changes (P3 is dry-run)
  python3 scripts/tracker_sync.py --sync --apply        # syncs, and also unlinks P3 work and cuts P3 rows

--p3 does only the P3 check. It needs no map file when --tracker names the top
issue. It changes nothing without --apply.

  python3 scripts/tracker_sync.py --p3 [--tracker N ...] [--apply]

Migration: makes missing layer issues, adds --label labels, and writes those
changes, moves, layer states, and the tracker body unless --dry-run is set. A
map with body: none stops the tracker body rewrite only, while --apply still
cuts P3 rows. A layer that
exists, under the tracker or not, is used again, so a rerun after a crash
creates no duplicate. Make each slice: label first: a new layer takes its
label's description as its body. Children of the tracker with no slice: label
are listed, each with the --label flag to give it one.

  python3 scripts/tracker_sync.py --migrate --dry-run       # lists the unlabeled, writes nothing
  python3 scripts/tracker_sync.py --migrate --dry-run \\
      --label N=slice:<part> --label M=slice:<part>       # prints every API call, writes nothing
  python3 scripts/tracker_sync.py --migrate --label ...     # creates layer issues, adds labels, and syncs (P3 dry-run)
  python3 scripts/tracker_sync.py --migrate --apply ...     # migrates, and also unlinks P3 work and cuts P3 rows

Undo:
1. Retitle the layer issues first, so the script stops finding them.
2. Move each child back under tracker T with this endpoint:
   gh api -X POST repos/OWNER/REPO/issues/T/sub_issues -F sub_issue_id=ID -F replace_parent=true
   Find the child numeric ID with: gh api repos/OWNER/REPO/issues/N --jq .id
3. Close the layer issues after the children move.
4. Remove an added slice: label with:
   gh issue edit N --remove-label <label>
5. To undo a tracker body write, read the GitHub issue edit history. Put back
   the lost text without overwriting later hand edits. For a cut row, do
   step 6.
6. To get back a cut body row, first remove the P3 label from each P3 issue
   that the row names. Then read the edit history of the body that held the
   row (the job log says `body row in #N`), and add back only the lost line
   there. Keep later hand edits. An unlinked P3 issue stays unlinked while it
   has the P3 label.
"""
import argparse
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tracker_config import (  # noqa: E402
    ACCEPTED,
    BODY_LINE,
    DEFAULT_CONFIG,
    EXEMPT_ITEM,
    EXEMPT_LINE,
    HEADING_LINE,
    LAYER_LINE,
    TRACKER_LINE,
    load_config,
    other_map_slices,
)
import tracker_p3  # noqa: E402  no P3 work under a tracker
from tracker_plan import (  # noqa: E402
    SLICE,
    add_call,
    find_layers,
    one_per_title,
    parse_label_pairs,
    plan_layers,
    slices_of,
    sync_plan,
    unlabeled,
)
import tracker_progress  # noqa: E402  the progress bars of the body (#379)

DEFAULT_EXEMPT = tracker_progress.DEFAULT_EXEMPT


# The part below talks to GitHub. Offline tests check sync, main, and tested
# migrate step order through FakeGitHub. Offline tests do not run live gh
# subprocess calls, layer creation, or label addition.

def gh(*args):
    # utf-8, not the locale's code page: a body that is read and written back must not change
    done = subprocess.run(["gh", "api", *args], capture_output=True, text=True, encoding="utf-8")
    if done.returncode:
        raise RuntimeError(done.stderr.strip())
    return done.stdout


def run(repo, call, dry_run, note=""):
    method, path, fields = call
    args = ["-X", method, f"repos/{repo}/{path}"]
    for key, value in fields.items():
        if isinstance(value, list):
            args += [arg for item in value for arg in ("-f", f"{key}[]={item}")]
        elif isinstance(value, str):
            args += ["-f", f"{key}={value}"]
        else:
            args += ["-F", f"{key}={json.dumps(value)}"]
    if dry_run:
        print(f"would run: {shlex.join(['gh', 'api', *args])}{note}")
        return {}
    return json.loads(gh(*args) or "{}")


ROW = (".[] | select(.pull_request == null) | "
       "{number, id, state, title, labels: [.labels[].name], parent_issue_url}")


def rows(path):
    return [json.loads(line) for line in gh("--paginate", path, "--jq", ROW).splitlines()]


def children_of(repo, number):
    if isinstance(number, str):  # a layer the dry-run has not created
        return []
    return rows(f"repos/{repo}/issues/{number}/sub_issues?per_page=100")


def labeled_issues(repo, config):
    """Every issue (any state) with a configured slice: label, by REST for the numeric id."""
    seen = {}
    for label in config:
        for item in rows(f"repos/{repo}/issues?labels={label}&state=all&per_page=100"):
            seen[item["number"]] = item
    return list(seen.values())


def layer_groups(repo, tracker, layers, config, exempt=()):
    """(tracker body, one group per layer in map order), read with paged REST calls.

    A layer the dry-run has not made is left out. Its bar shows on the next run.
    """
    groups = [tracker_progress.group(config[label], children_of(repo, layers[label]), exempt)
              for label in config if isinstance(layers.get(label), int)]
    return json.loads(gh(f"repos/{repo}/issues/{tracker}"))["body"] or "", groups


def sync(repo, config, tracker, layers, tracker_kids, issues, dry_run,
         new=(), write_body=True, exempt=(), other_slices=(), joined=None):
    """Run the plan. Returns the refusal message when the body was not written, else ""."""
    # A layer is a child of the tracker, an orphan the migration found among the
    # labeled issues, or new. tracker_kids is read before the orphans are linked.
    states = {k["number"]: k["state"] for k in [*issues, *tracker_kids]}
    states.update({layer: "open" for layer in new})
    children = {layer: children_of(repo, layer) for layer in layers.values()}
    children[tracker] = tracker_kids
    calls, warnings = sync_plan(
        issues, children, layers, states, tracker, config, exempt, other_slices,
        repo=repo,
        parent_lookup=lambda parent_repo, parent_num: tracker_p3.read_issue(
            gh, parent_repo, parent_num))
    number_of = {i["id"]: i["number"] for kids in [issues, *children.values()] for i in kids}
    for call in calls:
        moved = call[2].get("sub_issue_id")
        run(repo, call, dry_run, f"  # moves #{number_of[moved]}" if moved else "")
        if moved and joined is not None:
            joined.append(number_of[moved])
    body, groups = (layer_groups(repo, tracker, layers, config, exempt) if exempt
                    else layer_groups(repo, tracker, layers, config))  # read after the moves
    try:
        if not write_body:  # the repo set body: none, so the body is never read as text
            raise LookupError
        shaped, refused = tracker_progress.shape(body), ""
    except ValueError as err:  # the warnings still print, and main() exits 1
        shaped, refused = body, str(err)
    except LookupError:
        shaped, refused = body, ""
    if shaped != body:
        calls.append(("PATCH", f"issues/{tracker}", {"body": shaped}))
        run(repo, calls[-1], dry_run, "  # cuts the old bars from the body")
    print("\n".join(warnings + [f"{len(calls)} calls"]))
    return refused


def migrate(repo, config, tracker, extra, dry_run, write_body=True, exempt=(), other_slices=(),
            joined=None):
    tracker_kids = children_of(repo, tracker)
    by_number = {k["number"]: k for k in tracker_kids}
    missing = sorted(set(extra) - set(by_number))
    if missing:
        raise ValueError(f"--label names issues that are not under #{tracker}: {missing}")
    issues = labeled_issues(repo, config)
    layers, calls, create = plan_layers(config, tracker_kids, issues, tracker)
    for call in calls:
        run(repo, call, dry_run, "  # links a layer made by a crashed run")
    if joined is not None:
        joined += [layers[label] for label in config
                   if label not in create and isinstance(layers.get(label), int)]
    for label in create:
        what = gh(f"repos/{repo}/labels/{label}", "--jq", ".description").strip()
        body = (f"{what}. Every issue labeled `{label}` is a sub-issue here. "
                "scripts/tracker_sync.py keeps this list up to date, so nobody edits it by hand.")
        made = run(repo, ("POST", "issues", {"title": config[label], "body": body,
                                             "labels": [label]}), dry_run)
        layers[label] = made.get("number", f"<new {config[label]}>")
        run(repo, add_call(tracker, made.get("id", f"<id of new {config[label]}>")), dry_run)
    for number, label in extra.items():
        run(repo, ("POST", f"issues/{number}/labels", {"labels": [label]}), dry_run)
        issues.append(dict(by_number[number], labels=by_number[number]["labels"] + [label]))
    new = [layers[label] for label in create]
    return sync(repo, config, tracker, layers, tracker_kids, issues, dry_run,
                new, write_body, exempt, other_slices, joined)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--sync", action="store_true",
        help="put the tracker in order: writes moves, layer states, and the tracker body "
             "unless --dry-run is set. A map with body: none stops the tracker body "
             "rewrite only, while --apply still cuts P3 rows.")
    parser.add_argument(
        "--migrate", action="store_true",
        help="make missing layer issues, add --label labels to named issues, and write "
             "those changes, moves, layer states, and the tracker body unless --dry-run "
             "is set. A map with body: none stops the tracker body rewrite only, while "
             "--apply still cuts P3 rows.")
    parser.add_argument("--order", action="store_true",
                        help="print the open tickets in start order, and write nothing")
    parser.add_argument("--counts", action="store_true",
                        help="print closed and total tickets per layer, and write nothing")
    parser.add_argument("--p3", action="store_true",
                        help="only check that no P3 work is under a tracker")
    parser.add_argument("--tracker", action="append", default=[], type=int,
                        help="with --p3: a top issue number (default: the one in the map file)")
    parser.add_argument(
        "--apply", action="store_true",
        help="with --sync, --migrate, or --p3: also unlink P3 work and cut pure P3 body "
             "rows, then read the tree back")
    parser.add_argument(
        "--dry-run", action="store_true",
        help="print planned API calls and write nothing (stops moves, layer issue creation, "
             "label additions, state updates, and body writes)")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG,
                        help=f"the label-to-layer map (default {DEFAULT_CONFIG})")
    parser.add_argument("--other-config", action="append", default=[], type=Path,
                        help="another tracker map file whose slice labels to skip")
    parser.add_argument("--strict", action="store_true",
                        help="with --sync: exit 1 while an open issue has no slice: label")
    parser.add_argument("--label", action="append", default=[], metavar="N=slice:x",
                        help="with --migrate: add this slice label to issue N, then move it")
    args = parser.parse_args()
    writes = args.sync or args.migrate or args.p3
    if (args.sync + args.migrate + args.order + args.counts + args.p3 != 1
            or (args.label and not args.migrate) or (args.strict and not args.sync)
            or (args.tracker and not args.p3)
            or (args.apply and (args.dry_run or not writes))):
        parser.error("give --sync [--strict], or --migrate [--label N=slice:x ...], or "
                     "--p3 [--tracker N ...], each with optional --apply or --dry-run, "
                     "or --order, or --counts")
    repo = os.environ.get("GITHUB_REPOSITORY") or subprocess.run(
        ["gh", "repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner"],
        capture_output=True, text=True, check=True).stdout.strip()
    try:
        if args.tracker:
            hand = [tracker_p3.enforce(gh, repo, n, apply=args.apply) for n in args.tracker]
            return 1 if any(hand) else 0
        tracker, config, exempt, write_body = load_config(args.config)
        other_slices = other_map_slices(args.config, args.other_config)
        extra = parse_label_pairs(args.label, config)
        for number in extra:  # refuse before any write
            item = tracker_p3.read_issue(gh, repo, number)
            if item:
                tracker_p3.refuse(item)
        if args.p3:
            return 1 if tracker_p3.enforce(gh, repo, tracker, config.values(), args.apply) else 0
        if args.apply:  # first, so the sync reads the fixed tree
            tracker_p3.enforce(gh, repo, tracker, config.values(), True, verdict=False)
        joined = []  # what the sync adds; a dry run reads these as if they had moved

        def check():  # after the moves: a moved ticket can bring P3 work with it
            return tracker_p3.enforce(gh, repo, tracker, config.values(), args.apply,
                                      joined if args.dry_run else ())

        if args.migrate:
            refused = migrate(repo, config, tracker, extra,
                              args.dry_run, write_body, exempt, other_slices, joined)
            hand = check()
            if refused:
                print(refused, file=sys.stderr)
            return 1 if refused or hand else 0
        tracker_kids = children_of(repo, tracker)
        layers = find_layers(tracker_kids, config)
        if args.order or args.counts:
            groups = (layer_groups(repo, tracker, layers, config, exempt) if exempt
                      else layer_groups(repo, tracker, layers, config))[1]
            if args.counts:
                print("\n".join(f"{t}: {d} of {n} closed" for t, d, n in tracker_progress.counts(groups)))
            else:
                print("\n".join(map(str, tracker_progress.start_order(groups))))
            return 0
        refused = ""
        if layers:
            refused = sync(repo, config, tracker, layers, tracker_kids,
                           labeled_issues(repo, config), args.dry_run,
                           write_body=write_body, exempt=exempt, other_slices=other_slices,
                           joined=joined)
        else:
            print(f"#{tracker} has no layer issues yet, run --migrate first. Nothing synced.")
        hand = check() if args.sync else 0
        lost = unlabeled(rows(f"repos/{repo}/issues?state=open&per_page=100"),
                         tracker, config, exempt)
    except (ValueError, RuntimeError) as err:
        print(err, file=sys.stderr)
        return 1
    if lost:
        print("\n".join(lost))
    if refused:
        print(refused, file=sys.stderr)
    return 1 if refused or hand or (lost and args.strict) else 0


if __name__ == "__main__":
    sys.exit(main())
