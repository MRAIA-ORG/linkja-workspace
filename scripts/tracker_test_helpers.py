"""Shared offline helpers for tracker P3 tests. Blocks real gh calls."""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HOME = tempfile.mkdtemp()
os.environ.update(HOME=HOME, USERPROFILE=HOME, GH_CONFIG_DIR=HOME, GITHUB_REPOSITORY="o/r")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import tracker_sync  # noqa: E402


def no_process(*args, **kwargs):
    raise AssertionError(f"a test started a process: {args}")


subprocess.run = no_process

GOAL = "ELI5: This page counts the release.\n\nGoal: v2 is out. Due 2026-12-16."
MAP = 'tracker: 1\nlayers:\n  "slice:core": "Layer: Core"\n'


class FakeGitHub:
    """Issues and sub-issue links in memory, answering the calls the scripts make."""

    def __init__(self):
        self.issues, self.subs, self.writes, self.issue_reads = {}, {}, [], []
        self.stuck, self.broken, self.gone = False, set(), set()

    def add(self, number, *labels, parent=None, parent_repo="o/r", repo="o/r",
            title=None, body="", state="open"):
        issue_id = 9000 + number if repo == "o/r" else 100000 + len(self.issues)
        self.issues[(repo, number)] = {
            "number": number, "id": issue_id, "state": state, "body": body,
            "title": title or f"Issue {number}", "labels": list(labels)}
        if parent:
            parent_key = parent if isinstance(parent, tuple) else (parent_repo, parent)
            self.subs.setdefault(parent_key, []).append((repo, number))

    def parent_url(self, key):
        for parent, kids in self.subs.items():
            if key in kids:
                return f"https://api.github.com/repos/{parent[0]}/issues/{parent[1]}"
        return None

    def node(self, key, include_parent=True):
        out = {**self.issues[key], "repository_url": f"https://api.github.com/repos/{key[0]}",
               "pull_request": False, "subs": len(self.subs.get(key, []))}
        if include_parent:
            out["parent_issue_url"] = self.parent_url(key)
        return out

    def kids(self, number, repo="o/r"):
        return [n for _, n in self.subs.get((repo, number), [])]

    def __call__(self, *args):
        method = args[args.index("-X") + 1] if "-X" in args else "GET"
        jq_expr = args[args.index("--jq") + 1] if "--jq" in args else None
        include_parent = jq_expr is None or "parent_issue_url" in jq_expr
        path = next(a for a in args if a.startswith("repos/"))
        fields = dict(a.split("=", 1) for flag, a in zip(args, args[1:]) if flag in ("-f", "-F"))
        parts = path.split("?")[0].split("/")
        repo, rest = f"{parts[1]}/{parts[2]}", parts[3:]
        if method != "GET":
            self.writes.append((method, "/".join(rest), fields))
        if rest == ["issues"] and method == "GET":
            wanted = path.split("labels=")[1].split("&")[0] if "labels=" in path else None
            return "\n".join(json.dumps(self.node(k, include_parent)) for k, v in self.issues.items()
                             if k[0] == repo and (wanted is None or wanted in v["labels"])
                             and ("state=open" not in path or v["state"] == "open"))
        key = (repo, int(rest[1]))
        if method == "GET" and len(rest) == 2 and rest[0] == "issues":
            self.issue_reads.append(key)
        if key in self.broken:
            raise RuntimeError("gh: Server Error (HTTP 502)")
        if key in self.gone:
            raise RuntimeError("gh: Gone (HTTP 410)")
        if key not in self.issues:
            raise RuntimeError("gh: Not Found (HTTP 404)")
        if rest[2:] == ["sub_issues"] and method == "GET":
            return "\n".join(json.dumps(self.node(k, include_parent)) for k in self.subs.get(key, []))
        if rest[2:] == ["sub_issues"]:
            child = next(k for k, v in self.issues.items() if v["id"] == int(fields["sub_issue_id"]))
            for kids in self.subs.values():
                if child in kids:
                    kids.remove(child)
            self.subs.setdefault(key, []).append(child)
        elif rest[2:] == ["sub_issue"] and method == "DELETE":
            if not self.stuck:
                self.subs[key] = [k for k in self.subs[key]
                                  if self.issues[k]["id"] != int(fields["sub_issue_id"])]
        elif method == "PATCH":
            if not self.stuck:
                self.issues[key].update(fields)
        elif method != "GET":
            raise AssertionError(f"unexpected call: {args}")
        return json.dumps(self.node(key))


def tree(body=GOAL):
    """Tracker #1, layer #2 under it, open work #3 under the layer."""
    hub = FakeGitHub()
    hub.add(1, "tracker", title="Goal", body=body)
    hub.add(2, "slice:core", parent=1, title="Layer: Core")
    hub.add(3, "slice:core", "P2", parent=2)
    return hub


def run(hub, *argv, map_text=MAP):
    """main() with gh replaced by hub. Returns (exit code, stdout + stderr)."""
    path = Path(tempfile.mkdtemp()) / "map.yml"
    path.write_text(map_text, encoding="utf-8")
    saved, saved_argv = tracker_sync.gh, sys.argv
    tracker_sync.gh, sys.argv = hub, ["tracker_sync.py", *argv, "--config", str(path)]
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = tracker_sync.main()
    except SystemExit as stop:
        code = stop.code
    finally:
        tracker_sync.gh, sys.argv = saved, saved_argv
    return code, out.getvalue()


def kept(body, *also_p3):
    """--p3 --apply must leave this body as it is and ask for a hand edit."""
    hub = tree(body)
    for number in (10, *also_p3):
        hub.add(number, "P3")
    code, out = run(hub, "--p3", "--apply")
    assert hub.issues[("o/r", 1)]["body"] == body, (body, hub.issues[("o/r", 1)]["body"], out)
    return code, out
