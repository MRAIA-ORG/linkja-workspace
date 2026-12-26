"""Pure planning logic for tracker_sync.py.

Computes layer matches, orphan layer attachments, --label argument parsing,
sub-issue move and layer state API calls (sync_plan), and unlabeled open issue
warnings without calling GitHub directly.
"""
import re

import tracker_p3
import tracker_progress

SLICE = "slice:"
PARENT_URL = re.compile(r"/repos/([^/]+/[^/]+)/issues/(\d+)$")


def parent_key(item):
    """Return (repo, number) from parent_issue_url, or None when absent."""
    url = item.get("parent_issue_url") or ""
    match = PARENT_URL.search(url)
    return (match[1], int(match[2])) if match else None


def slices_of(labels):
    """The slice: labels in a list of label names, in lower case, sorted."""
    return sorted(name.lower() for name in labels if name.lower().startswith(SLICE))


def one_per_title(issues, title):
    """Return the one issue with this title, or None. Raises ValueError for two."""
    found = [i for i in issues if i["title"] == title]
    if len(found) > 1:
        numbers = ", ".join(f"#{i['number']}" for i in found)
        raise ValueError(f'{numbers} are all titled "{title}". Retitle or close all but one.')
    return found[0] if found else None


def find_layers(children, config):
    """Return {slice label: layer number} for the tracker's children titled as a layer."""
    found = {label: one_per_title(children, title) for label, title in config.items()}
    return {label: layer["number"] for label, layer in found.items() if layer}


def plan_layers(config, children, labeled, tracker):
    """Return (layers found, calls to attach orphan layers, labels whose layer to create).

    children: the tracker's sub-issues. labeled: every issue with a slice: label.
    """
    layers, calls, create = find_layers(children, config), [], []
    for label, title in config.items():
        if label in layers:  # already exists under the tracker
            continue
        orphan = one_per_title([i for i in labeled if label in slices_of(i["labels"])], title)
        if orphan:  # made by a run that crashed before it linked it
            tracker_p3.refuse(orphan)
            layers[label] = orphan["number"]
            calls.append(add_call(tracker, orphan["id"]))
        else:
            create.append(label)
    return layers, calls, create


def parse_label_pairs(pairs, config):
    """Turn ["301=slice:tooling", ...] into {301: "slice:tooling"}. Raises ValueError."""
    labels = {}
    for pair in pairs:
        match = re.fullmatch(r"(\d+)=(\S+)", pair)
        if not match or match[2] not in config:
            raise ValueError(f"--label {pair}: give N=label, with a label from the map file")
        labels[int(match[1])] = match[2]
    return labels


def add_call(parent, issue_id):
    return ("POST", f"issues/{parent}/sub_issues",
            {"sub_issue_id": issue_id, "replace_parent": True})


def sync_plan(issues, children, layers, layer_states, tracker, config,
              exempt=(), other_slices=(), repo="", parent_lookup=None):
    """Return (API calls, warning lines) that put the tracker in order.

    issues: every issue with a slice: label (number, id, state, title, labels,
    optional parent_issue_url).
    children: {layer or tracker number: [its sub-issues]}.
    layers: {slice label: layer number}. layer_states: {layer number: state}.
    repo: owner/repo for matching loaded issues against parent_issue_url.
    parent_lookup: optional (parent_repo, parent_num) -> issue dict or None.
    """
    calls, warnings = [], []
    parent_of = {kid["number"]: p for p, kids in children.items() for kid in kids}
    parent_cache = {}
    for item in issues:
        item_repo = tracker_p3.repo_of(item, repo)
        if item_repo:
            parent_cache[(item_repo.lower(), item["number"])] = item
    members = {layer: {kid["number"]: kid["state"] for kid in children[layer]
                       if not tracker_progress.exempt_labels(kid.get("labels", ()), exempt)
                       and not tracker_p3.is_p3(kid)}
               for layer in layers.values()}
    labeled = {i["number"] for i in issues}

    def move(item, target):
        calls.append(add_call(target, item["id"]))
        members.get(parent_of.get(item["number"]), {}).pop(item["number"], None)
        if target in members:
            members[target][item["number"]] = item["state"]

    def parent_block(item, target):
        url = item.get("parent_issue_url") or ""
        if not url:
            return False, ""
        ref = parent_key(item)
        if not ref:
            return True, (f"#{item['number']} skipped: could not read parent {url} "
                          f"(not moved to #{target}).")
        parent_repo, parent_num = ref
        key = (parent_repo.lower(), parent_num)
        if key not in parent_cache:
            parent_cache[key] = parent_lookup(parent_repo, parent_num) if parent_lookup else None
        parent = parent_cache[key]
        name = (f"#{parent_num}" if not repo or parent_repo.lower() == repo.lower()
                else f"{parent_repo}#{parent_num}")
        if parent is None:
            return True, (f"#{item['number']} skipped: could not read parent {name} "
                          f"(not moved to #{target}).")
        if tracker_p3.is_p3(parent):
            msg = (f"#{item['number']} kept under P3 parent {name} (not moved to #{target})."
                   if item["state"] == "open" else "")
            return True, msg
        return False, ""

    for item in issues:
        number = item["number"]
        if number == tracker or item["title"] in config.values():  # layers are found by title
            continue
        if tracker_p3.is_p3(item):  # never added; enforce() takes out one that is in
            if item["state"] == "open" and number not in parent_of and slices_of(item["labels"]):
                warnings.append(f"#{number} not added: {tracker_p3.REFUSAL}.")
            continue
        warn = tracker_progress.skip_warning(item, exempt, other_slices)
        if warn:
            warnings.append(warn)
            continue
        slices = slices_of(item["labels"])
        if len(slices) > 1:
            warnings.append(f"#{number} skipped: {len(slices)} slice labels "
                            f"({', '.join(slices)}). Keep one.")
        elif not slices:
            continue
        elif slices[0] not in layers:
            warnings.append(f"#{number} skipped: #{tracker} has no layer for {slices[0]}.")
        elif parent_of.get(number) != layers[slices[0]]:
            target = layers[slices[0]]
            blocked, warn = (False, "") if number in parent_of else parent_block(item, target)
            if blocked:
                if warn:
                    warnings.append(warn)
            else:
                move(item, target)

    def unmapped(kid):  # issues are fetched by the labels of the map, so a kid can hold another
        names = slices_of(kid["labels"])
        return names and (f"#{kid['number']} has {', '.join(names)}, which is not in the "
                          "map file. Add it to the map, or relabel the issue.")

    for layer in layers.values():
        for kid in children[layer]:
            if kid["number"] not in labeled and not tracker_p3.is_p3(kid):
                warn = tracker_progress.skip_warning(kid, exempt, other_slices)
                if warn:
                    warnings.append(warn)
                else:
                    move(kid, tracker)
                    if unmapped(kid):
                        warnings.append(unmapped(kid))
    for kid in children.get(tracker, []):
        if (kid["number"] not in labeled and kid["number"] not in layers.values()
                and not tracker_p3.is_p3(kid)):
            warn = tracker_progress.skip_warning(kid, exempt, other_slices)
            warnings.append(warn or unmapped(kid) or
                            f"#{kid['number']} under #{tracker} has no slice: label "
                            f"(give it one: --label {kid['number']}=slice:<part>)")

    for layer, states in members.items():
        done = bool(states) and all(s == "closed" for s in states.values())
        want = "closed" if done else "open"
        if want != layer_states[layer]:
            calls.append(("PATCH", f"issues/{layer}", {"state": want}))
    return calls, warnings


def unlabeled(open_issues, tracker, config, exempt):
    """Return one line per open issue that no tracker can see.

    Skipped: a P3 issue (it belongs to no tracker), an issue with any slice:
    label, the tracker, a layer (by title), and an issue with a label in
    tracker_progress.DEFAULT_EXEMPT or exempt. Case is ignored.
    """
    return [f"#{i['number']} has no slice: label ({i['title']})" for i in open_issues
            if i["number"] != tracker and i["title"] not in config.values()
            and not slices_of(i["labels"]) and not tracker_p3.is_p3(i)
            and not tracker_progress.exempt_labels(i["labels"], exempt)]
