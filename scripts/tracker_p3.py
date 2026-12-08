"""A tracker never holds P3 work (owner rule 2026-12-08).

No P3 issue is a sub-issue of a tracker or of anything under one, at any depth,
and none is a row in a tracker body or a layer body. A P3 issue stays open with
its P3 label and no tracker parent. Nothing here closes or relabels it.

scan() reads one tracker tree and returns what breaks the rule. enforce() prints
that list. With apply=True it also unlinks each sub-issue, cuts each body row,
reads the tree back, and raises RuntimeError if a P3 is still there. It returns
the number of rows left for a hand edit.

A row is a table line, a list item, or a line that starts with an issue
reference. --apply cuts it only when it is an entry and nothing else: a table
row or a one-line list item, every reference in it is a P3 issue, and the rest
of the text is at most that issue's title and a status word. Any other row that
names a P3 issue (prose, a paragraph, an item with more lines, other work, a
pull request, a 404) is left alone and printed for a hand edit. While one is
left, the run is not clean and exits 1. Fenced code is not read.

Bodies read: the tracker, each issue under it that has sub-issues, at any
depth, and each one titled as a layer or labeled tracker. A P3 issue, and what
leaves the tree with it, is not a tracker body, so it is not edited. Nor is the
body of a work ticket with no sub-issues.

gh is a function that takes the arguments of `gh api` and returns its stdout.
"""
import json
import re

P3 = "p3"  # the priority label that no tracker holds
LAYER_PREFIX = "Layer:"  # the layer title form of the goal-tracker skill
REFUSAL = "it is P3, and a tracker never holds P3 work"

NODE = ("{number, id, state, title, body, labels: [.labels[].name], "
        "repository_url, pull_request: (.pull_request != null), "
        "subs: (.sub_issues_summary.total // 0)}")
REF = re.compile(r"https://github\.com/([\w.-]+/[\w.-]+)/issues/(\d+)\b"
                 r"|(?<![\w&/#.-])((?:[\w.-]+/)?[\w.-]*\w)?#(\d+)\b")  # also repo#N
ROW = re.compile(r"\s*(?:\||[-*+]\s|\d+[.)]\s)")
FENCE = re.compile(r"\s*(?:(`{3,})[^`]*|(~{3,}).*)$")  # an opening fence
ITEM = re.compile(r"(\s*)(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s+)?")  # list marker, checkbox
HEADING = re.compile(r"\s*#{1,6}\s")
DELIMITER = re.compile(r"\s*\|?[\s:|-]*-[\s:|-]*$")  # under a table header
STATUS = ("open", "closed", "done", "todo", "p3")


def is_p3(item):
    return any(name.lower() == P3 for name in item.get("labels", ()))


def refuse(item):
    """Raise ValueError when item may not be added under a tracker."""
    if is_p3(item):
        raise ValueError(f"#{item['number']} was not added: {REFUSAL}. Leave it with no "
                         "tracker parent, or ask the owner for another priority.")


def full_name(name, repo):
    """The owner/repo of a reference. A bare repo name has the owner of repo."""
    if not name:
        return repo
    return name if "/" in name else f"{repo.split('/')[0]}/{name}"


def refs(line, repo):
    """The (repo, number) of each issue the line names, in order, each once."""
    found = [(m[1], int(m[2])) if m[1] else (full_name(m[3], repo), int(m[4]))
             for m in REF.finditer(line)]
    return list(dict.fromkeys(found))


def one_line_entry(lines, index):
    """True for a table row or a list item that no other line belongs to."""
    line = lines[index]
    following = lines[index + 1] if index + 1 < len(lines) else ""
    if line.lstrip().startswith("|"):
        return not DELIMITER.match(following)  # cutting a header breaks the table
    item = ITEM.match(line)
    if not item:
        return False
    indent = len(item[1])
    later = next((x for x in lines[index + 1:] if x.strip()), "")
    if len(later) - len(later.lstrip()) > indent:
        return False  # a continuation or a child item
    return (not following.strip() or bool(ITEM.match(following) or HEADING.match(following))
            or following.lstrip().startswith("|"))


def only_names(line, titles):
    """True when the line holds references, these titles and status words, no more."""
    item = ITEM.match(line)
    text = line[item.end():] if item else line
    for title in titles:
        text = re.sub(rf"(?<!\w){re.escape(title)}(?!\w)", " ", text, flags=re.IGNORECASE)
    text = re.sub(rf"\b(?:{'|'.join(STATUS)})\b", " ", REF.sub(" ", text), flags=re.IGNORECASE)
    return not re.search(r"\w", text)


def rows_of(body, repo):
    """(index, line, refs, one_line_entry) for each row of a body that names an issue."""
    lines = [x.rstrip("\r") for x in (body or "").split("\n")]
    fence = ""  # the characters that opened the code block we are in
    for index, line in enumerate(lines):
        text = line.strip()
        if fence:  # closes on the same character, at least as long, and nothing else
            if text.startswith(fence) and not text.strip(fence[0]):
                fence = ""
            continue
        opening = FENCE.match(line)
        if opening:
            fence = opening[1] or opening[2]
            continue
        if not (ROW.match(line) or REF.match(text) or text.startswith("[#")):
            continue
        named = refs(line, repo)
        if named:
            yield index, line, named, one_line_entry(lines, index)


def read_issue(gh, repo, number):
    """One issue, or None when GitHub has no issue of that number. Other errors raise."""
    try:
        out = gh(f"repos/{repo}/issues/{number}", "--jq", NODE)
    except RuntimeError as err:
        if "HTTP 404" in str(err) or "HTTP 410" in str(err):
            return None
        raise
    return json.loads(out)


def sub_issues(gh, repo, number):
    out = gh("--paginate", f"repos/{repo}/issues/{number}/sub_issues?per_page=100",
             "--jq", f".[] | {NODE}")
    return [json.loads(line) for line in out.splitlines()]


def repo_of(item, default):
    url = item.get("repository_url") or ""
    return "/".join(url.split("/")[-2:]) if url else default


def scan(gh, repo, tracker, layer_titles=(), joining=()):
    """Return (findings, notes, hand) for the tree of one tracker.

    joining: issue numbers that a dry run would add, read as if already in the tree.
    hand: one line for each row that names P3 work and must be edited by hand.

    A finding has: kind ("sub-issue" or "body row"), repo, number, title, state,
    parent_repo and parent (the issue that holds the link or the row), tracker.
    A sub-issue finding has id too, a body row finding has line.
    """
    root = read_issue(gh, repo, tracker)
    if root is None:
        raise ValueError(f"{repo}#{tracker}: no such issue, so no tree to check.")
    findings, notes, hand, cache = [], [], [], {}
    queue, seen = [(repo, root, False)], {(repo, tracker)}  # False: it stays in the tree
    for number in joining:
        item = read_issue(gh, repo, number)
        if item and not is_p3(item) and (repo, number) not in seen:
            seen.add((repo, number))
            queue.append((repo, item, False))

    def found(kind, item_repo, item, parent_repo, parent, **extra):
        findings.append({"kind": kind, "repo": item_repo, "number": item["number"],
                         "title": item["title"], "state": item["state"],
                         "parent_repo": parent_repo, "parent": parent, "tracker": tracker, **extra})

    while queue:
        node_repo, node, leaves = queue.pop(0)
        number = node["number"]
        is_root = (node_repo, number) == (repo, tracker)
        holds_rows = not leaves and (is_root or node.get("subs")
                                     or node["title"].startswith(LAYER_PREFIX)
                                     or node["title"] in layer_titles
                                     or any(n.lower() == "tracker" for n in node["labels"]))
        for _, line, named, entry in rows_of(node.get("body"), node_repo) if holds_rows else ():
            for key in named:
                if key not in cache:
                    cache[key] = read_issue(gh, *key)
            held = [(key, cache[key]) for key in named
                    if cache[key] and not cache[key].get("pull_request") and is_p3(cache[key])]
            if not held:
                continue
            if entry and len(held) == len(named) and only_names(line, [i["title"] for _, i in held]):
                key, item = held[0]
                found("body row", key[0], item, node_repo, number, line=line)
            else:
                names = ", ".join(f"{k[0]}#{k[1]}" for k, _ in held)
                hand.append(f"{node_repo}#{number} body: a row with more than a P3 entry names "
                            f"{names}. Not cut. Edit it by hand: {line}")
        if not (is_root or node.get("subs")):
            continue
        for kid in sub_issues(gh, node_repo, number):
            kid_repo = repo_of(kid, node_repo)
            if is_p3(kid):
                found("sub-issue", kid_repo, kid, node_repo, number, id=kid["id"])
                if kid.get("subs"):
                    notes.append(f"{kid_repo}#{kid['number']} is P3 and has {kid['subs']} "
                                 "sub-issues. They leave the tree with it.")
            if (kid_repo, kid["number"]) not in seen:
                seen.add((kid_repo, kid["number"]))
                queue.append((kid_repo, kid, leaves or is_p3(kid)))
    return findings, notes, hand


def describe(finding, home):
    def name(repo, number):
        return f"#{number}" if repo == home else f"{repo}#{number}"

    where = name(finding["parent_repo"], finding["parent"])
    place = (f"sub-issue of {where}" if finding["kind"] == "sub-issue"
             else f"body row in {where}: {finding['line'].strip()}")
    return (f"{name(finding['repo'], finding['number'])} ({finding['title']}) "
            f"[{finding['state']}], tracker #{finding['tracker']}, {place}")


def unlink(gh, findings):
    """Remove each sub-issue link and cut each body row. Never touches the P3 issue."""
    rows = {}
    for finding in findings:
        parent = (finding["parent_repo"], finding["parent"])
        if finding["kind"] == "sub-issue":
            gh("-X", "DELETE", f"repos/{parent[0]}/issues/{parent[1]}/sub_issue",
               "-F", f"sub_issue_id={finding['id']}")
        else:
            rows.setdefault(parent, set()).add(finding["line"])
    for (repo, number), lines in rows.items():
        body = read_issue(gh, repo, number)["body"] or ""  # fresh, so a late edit is kept
        cut = {i for i, line, _, entry in rows_of(body, repo) if entry and line in lines}
        kept = [x for i, x in enumerate(body.split("\n")) if i not in cut]
        gh("-X", "PATCH", f"repos/{repo}/issues/{number}", "-f", "body=" + "\n".join(kept))


def still_linked(gh, findings):
    """The sub-issue findings whose parent still lists them.

    scan() cannot see below an unlinked P3, so each old parent is read again.
    """
    return [f for f in findings if f["kind"] == "sub-issue"
            and any(k["id"] == f["id"] for k in sub_issues(gh, f["parent_repo"], f["parent"]))]


def enforce(gh, repo, tracker, layer_titles=(), apply=False, joining=(), verdict=True):
    """Print each break of the rule under one tracker. With apply, fix and read back.

    Returns the number of rows left for a hand edit. verdict=False is the pass
    before a sync: it prints no clean line and no hand rows, because the pass
    after the sync reads the tree again and says both.
    """
    findings, notes, hand = scan(gh, repo, tracker, layer_titles, joining)
    verb = "unlinks" if apply else "would unlink"
    for finding in findings:
        print(f"P3 {verb}: {describe(finding, repo)}")
    for note in notes + (hand if verdict else []):
        print(f"P3 note: {note}")
    if findings and not apply:
        print(f"P3 dry run: {len(findings)} to unlink, nothing changed. Add --apply to do it.")
    elif findings:
        unlink(gh, findings)
        left = still_linked(gh, findings) + scan(gh, repo, tracker, layer_titles)[0]
        if left:
            raise RuntimeError("P3 read-back failed, still under the tracker:\n" + "\n".join(
                dict.fromkeys(describe(f, repo) for f in left)))
        print(f"P3 read-back: {len(findings)} unlinked.")
    if verdict and hand:
        print(f"P3 check: #{tracker} is not clean: {len(hand)} P3 row(s) left for a hand edit.")
    elif verdict and not findings:
        print(f"P3 check: #{tracker} holds no P3 work.")
    return len(hand)
