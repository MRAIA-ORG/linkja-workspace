"""Read the tracker label-to-layer map file (default .github/tracker-layers.yml).

The map file is parsed line by line with strict forms so the script never
guesses at YAML. load_config() returns (tracker number, {slice label: layer
title}, [exempt labels], write body?). other_map_slices() collects slice labels
from sibling map files in the same folder or extra configured paths.
"""
import re
from pathlib import Path

DEFAULT_CONFIG = Path(".github/tracker-layers.yml")
# The map file is read line by line, in exactly these forms, and any other line
# stops the script. It never guesses at YAML. A blank line or a # comment line
# is skipped. A leading BOM and a \r before each line end are removed.
TRACKER_LINE = re.compile(r"tracker: ([1-9][0-9]*)")
BODY_LINE = "body: none"  # the repo opts out: --sync never writes the tracker body
HEADING_LINE = "layers:"
EXEMPT_LINE = "exempt:"
EXEMPT_ITEM = re.compile(r'  - "([^"\\\x00-\x1f\x7f]+)"')
LAYER_LINE = re.compile(r'  "(slice:[a-z0-9-]+)": "([^"\\\x00-\x1f\x7f]+)"')
ACCEPTED = ('Write tracker: <number of the top issue>, then layers:, then each layer as '
            '"slice:<part>": "<title>" in double quotes, indented two spaces. '
            'An optional body: none line stops body writes. An optional exempt: line takes - "<label>" lines, indented two spaces.')


def load_config(path):
    """Return (tracker number, {slice label: layer title}, [exempt labels], write body?).

    The last item is False when the map file has the line "body: none".

    Raises ValueError for a missing file, a line in any form but the accepted
    ones (see ACCEPTED), a key given twice, or no tracker line.
    """
    try:
        text = Path(path).read_bytes().decode("utf-8-sig")  # drops a BOM, keeps each \r
    except OSError as err:
        raise ValueError(f"{path}: cannot read the map file ({err.strerror}).") from err
    tracker, entries, exempt, seen, section, write_body = None, {}, [], {}, None, True
    for number, line in enumerate(text.split("\n"), 1):
        line = line.removesuffix("\r")
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        tracker_match, layer_match = TRACKER_LINE.fullmatch(line), LAYER_LINE.fullmatch(line)
        item_match = EXEMPT_ITEM.fullmatch(line)
        if tracker_match:
            key, tracker, section = "tracker", int(tracker_match[1]), None
        elif line == BODY_LINE:
            key, section, write_body = "body", None, False
        elif line in (HEADING_LINE, EXEMPT_LINE):
            key = section = line
        elif layer_match and section == HEADING_LINE:
            key = layer_match[1]
            entries[key] = layer_match[2]
        elif item_match and section == EXEMPT_LINE:
            key = item_match[1]
            exempt.append(key)
        else:
            raise ValueError(f"{path} line {number}: cannot read {line!r}. {ACCEPTED}")
        if key in seen:
            raise ValueError(f"{path} line {number}: {key} is already on line {seen[key]}. "
                             "Keep one.")
        seen[key] = number
    if tracker is None:
        raise ValueError(f"{path}: no tracker line. {ACCEPTED}")
    return tracker, entries, exempt, write_body


def other_map_slices(config_path, extra_paths=()):
    """Slice labels from sibling tracker maps beside config_path or in extra_paths."""
    resolved, slices = {Path(config_path).resolve()}, set()
    parent = Path(config_path).parent
    candidates = ([p for p in sorted(parent.glob("*.y*ml")) if p.suffix in (".yml", ".yaml")]
                  if parent.is_dir() else [])
    for path in candidates:
        if path.resolve() in resolved:
            continue
        try:
            text = path.read_bytes().decode("utf-8-sig")
        except (OSError, UnicodeDecodeError):
            continue
        if any(TRACKER_LINE.fullmatch(ln.removesuffix("\r"))
               for ln in text.split("\n") if ln.strip() and not ln.lstrip().startswith("#")):
            resolved.add(path.resolve())
            slices.update(load_config(path)[1])
    for path in extra_paths:
        if Path(path).resolve() not in resolved:
            resolved.add(Path(path).resolve())
            slices.update(load_config(path)[1])
    return slices
