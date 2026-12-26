"""Pure Markdown scanning helpers for tracker_p3.py.

Finds issue references, fenced code blocks, tables, list items, and cuttable
one-line P3 entries in issue bodies without making GitHub API calls.
"""
import re

END = r"(?![A-Za-z0-9]|_+[A-Za-z0-9])"  # lets closing _ emphasis end a ref, not _word
OWNER = r"[A-Za-z0-9][A-Za-z0-9-]*"  # GitHub owners start with letter/digit, no _
REPO = r"(?=[\w.-]*[A-Za-z0-9])[\w.-]*\w"  # bare repo name, not only _
REF = re.compile(
    rf"https://github\.com/([\w.-]+/[\w.-]+)/issues/(\d+){END}"
    rf"|(?<![\w&/#.-])(_{{1,3}})(?:((?:{OWNER}/)?{REPO})#|#|[Gg][Hh]-)(\d+)\3{END}"
    rf"|(?<![\w&/#.-])(?:_{{0,3}}({OWNER}/{REPO})|({REPO}))#(\d+){END}"  # repo#N
    rf"|(?<![\w&/#.-])_{{0,3}}(?:#|[Gg][Hh]-)(\d+){END}"  # #N and GH-N
)
ROW = re.compile(r"\s*(?:\||[-*+]\s|\d+[.)]\s)")
QUOTE_ONE = re.compile(r" {0,3}>")
FENCE = re.compile(r"\s*(?:(`{3,})[^`]*|(~{3,}).*)$")  # an opening fence
ITEM = re.compile(r"(\s*)(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s+)?")  # list marker, checkbox
LIST_MARKER = re.compile(r"[ \t]*(?:[-*+]|\d+[.)])([ \t]+|$)")
HEADING = re.compile(r"\s*#{1,6}\s")
DELIMITER = re.compile(r"\s*\|?[\s:|-]*-[\s:|-]*$")  # under a table header
THEMATIC = re.compile(r"(?:\*(?:\s*\*){2,}|-(?:\s*-){2,}|_(?:\s*_){2,})$")
SETEXT = re.compile(r" {0,3}(?:=+|-+)\s*$")
HTML_BLOCK = re.compile(
    r" {0,3}<(?:!--|\?|!\[CDATA\[|![A-Za-z]|/?(?:address|article|aside|base|basefont|"
    r"blockquote|body|caption|center|col|colgroup|dd|details|dialog|dir|div|dl|dt|"
    r"fieldset|figcaption|figure|footer|form|frame|frameset|h[1-6]|head|header|hr|html|"
    r"iframe|legend|li|link|main|menu|menuitem|nav|noframes|ol|optgroup|option|p|param|"
    r"pre|script|search|section|style|summary|table|tbody|td|textarea|tfoot|th|thead|"
    r"title|tr|track|ul)(?:[\s>]|/>|$))", re.IGNORECASE
)
STATUS = ("open", "closed", "done", "todo", "p3")


def full_name(name, repo):
    """The owner/repo of a reference. A bare repo name has the owner of repo."""
    if not name:
        return repo
    return name if "/" in name else f"{repo.split('/')[0]}/{name}"


def refs(line, repo):
    """The (repo, number) of each issue the line names, in order, each once."""
    found = [(m[1], int(m[2])) if m[1]
             else (full_name(m[4], repo), int(m[5])) if m[5]
             else (full_name(m[6] or m[7], repo), int(m[8])) if m[8]
             else (repo, int(m[9]))
             for m in REF.finditer(line)]
    return list(dict.fromkeys(found))


def strip_quote(line):
    """Strip one leading blockquote marker (0-3 spaces + '>'), or return None."""
    match = QUOTE_ONE.match(line)
    if not match:
        return None
    rest = line[match.end():]
    if rest.startswith(" "):
        return rest[1:]
    if rest.startswith("\t"):
        col = match.end()
        return " " * (4 - (col % 4) - 1) + rest[1:]
    return rest


def unquote(line):
    """Return (quote_depth, inner_text) after leading blockquote markers."""
    depth, rest = 0, line
    while (nxt := strip_quote(rest)) is not None:
        depth, rest = depth + 1, nxt
    return depth, rest


def indent_cols(line):
    """Leading spaces and tabs in columns (4-column tab stops)."""
    expanded = line.expandtabs(4)
    return len(expanded) - len(expanded.lstrip(" "))


def strip_cols(line, count):
    """Strip count leading columns (4-column tab stops), or return None."""
    col = 0
    for i, ch in enumerate(line):
        if col >= count:
            return " " * (col - count) + line[i:]
        if ch == " ":
            col += 1
        elif ch == "\t":
            col += 4 - (col % 4)
        else:
            return None
    return " " * (col - count) if col >= count else None


def match_containers(line, containers):
    """Match active quote and list containers in order; return (kept, rest)."""
    kept, rest = [], line
    for kind, width, empty in containers:
        if kind == "quote":
            nxt = strip_quote(rest)
            if nxt is None:
                return kept, rest
            kept.append((kind, 0, False))
            rest = nxt
        elif not rest.strip():
            if empty:
                return kept, rest  # a blank line ends an empty list item
            kept.append((kind, width, False))
        else:
            nxt = strip_cols(rest, width)
            if nxt is None:
                return kept, rest
            kept.append((kind, width, False))
            rest = nxt
    return kept, rest


def link_start(text):
    """Leading Markdown [label](dest) with nested brackets, or empty."""
    if not text.startswith("["):
        return ""
    depth, esc = 0, False
    for i, ch in enumerate(text):
        if esc:
            esc = False
            continue
        if ch == "\\":
            esc = True
            continue
        depth += (ch == "[") - (ch == "]")
        if depth == 0:
            end = text.find(")", i + 2) if i > 1 and text[i + 1:i + 2] == "(" else -1
            return text[:end + 1] if end > i + 2 else ""
    return ""


def is_table_delimiter(header, following):
    """True when following is a table delimiter row for header."""
    if not DELIMITER.match(following):
        return False
    return header.lstrip().startswith("|") or "|" in following


def body_structure(lines):
    """Return (table_kinds, fenced_indices), honoring quoted/list fences and tables."""
    kinds, fenced = {}, set()
    containers = []
    fence, fence_containers = "", []
    in_indented_code, indented_containers = False, []
    in_table, table_containers, table_hand, prev_header = False, [], False, None
    prev_para, in_html_comment = False, False
    for i, line in enumerate(lines):
        if in_indented_code:
            kept, rest = match_containers(line, indented_containers)
            if len(kept) == len(indented_containers) and (not rest.strip() or indent_cols(rest) >= 4):
                fenced.add(i)
                in_table, prev_para, in_html_comment, prev_header = False, False, False, None
                continue
            in_indented_code = False
        if fence:
            kept, rest = match_containers(line, fence_containers)
            if len(kept) == len(fence_containers):
                fenced.add(i)
                in_table, prev_para, in_html_comment, prev_header = False, False, False, None
                f_text, f_col = rest.strip(), indent_cols(rest)
                if f_col < 4 and f_text.startswith(fence) and not f_text.strip(fence[0]):
                    fence = ""
                continue
            fence = ""  # blockquote or list item ended, closing its fence
        kept, rest = match_containers(line, containers)
        text, col = rest.strip(), indent_cols(rest)
        if len(kept) < len(containers):
            in_html_comment = False
        is_block_start = col < 4 and bool(
            THEMATIC.match(text) or HEADING.match(rest) or LIST_MARKER.match(rest)
            or FENCE.match(rest) or QUOTE_ONE.match(rest) or HTML_BLOCK.match(rest)
            or (prev_para and SETEXT.match(rest))
        )
        lazy = (len(kept) < len(containers) and prev_para and bool(text)
                and all(k == "list" for k, _, _ in containers[len(kept):])
                and not is_block_start)
        if lazy:
            containers = [(k, w, False) for k, w, _ in containers]
        else:
            containers = kept
            while rest.strip() and indent_cols(rest) < 4:
                if THEMATIC.match(rest.strip()):
                    break
                nxt = strip_quote(rest)
                if nxt is not None:
                    containers.append(("quote", 0, False))
                    rest = nxt
                    continue
                marker = LIST_MARKER.match(rest)
                if not marker:
                    break
                prefix = len(rest[:marker.start(1)].expandtabs(4))
                end = len(rest[:marker.end()].expandtabs(4))
                width = end if 1 <= end - prefix <= 4 else prefix + 1
                tail = " " * (end - width) + rest[marker.end():]
                containers.append(("list", width, not tail.strip()))
                rest = tail
        text, col = rest.strip(), indent_cols(rest)
        thematic = col < 4 and bool(THEMATIC.match(text))
        opening = FENCE.match(rest)
        if opening:
            in_table, prev_para, in_html_comment, prev_header = False, False, False, None
            if col < 4:
                fence, fence_containers = opening[1] or opening[2], list(containers)
            else:
                in_indented_code, indented_containers = True, list(containers)
            fenced.add(i)
            continue
        has_quote = any(k == "quote" for k, _, _ in containers)
        table_key = [(k, w) for k, w, _ in containers]
        if in_table:
            if (table_key == table_containers and text and not thematic
                    and not HEADING.match(rest) and not ITEM.match(rest)
                    and ("|" in rest or not DELIMITER.match(rest))):
                if "|" in rest:
                    kinds[i] = "hand" if table_hand or indent_cols(line) >= 4 else "data"
                prev_para, prev_header = False, None
                continue
            in_table = False
        if i + 1 < len(lines) and "|" in rest:
            next_kept, next_rest = match_containers(lines[i + 1], containers)
            if (len(next_kept) == len(containers) and not HEADING.match(rest)
                    and not ITEM.match(rest) and not DELIMITER.match(rest)
                    and is_table_delimiter(rest, next_rest)):
                kinds[i] = "hand" if has_quote or indent_cols(line) >= 4 else "header"
                prev_para, prev_header = False, (table_key, rest)
                continue
        if (prev_header and prev_header[0] == table_key and DELIMITER.match(rest)
                and is_table_delimiter(prev_header[1], rest)):
            in_table, table_containers = True, table_key
            table_hand = kinds[i - 1] == "hand"
            prev_para, prev_header = False, None
            continue
        prev_header = None
        if in_html_comment:
            if "-->" in rest:
                in_html_comment = False
            prev_para = False
        elif col < 4 and HTML_BLOCK.match(rest):
            if rest.lstrip().startswith("<!--") and "-->" not in rest:
                in_html_comment = True
            prev_para = False
        elif prev_para and col < 4 and SETEXT.match(rest):
            prev_para = False
        else:
            prev_para = bool(text) and col < 4 and not thematic and not HEADING.match(rest)
    return kinds, fenced


def one_line_entry(lines, index, table=None):
    """True for a table data row or a list item that no other line belongs to."""
    line = lines[index]
    following = lines[index + 1] if index + 1 < len(lines) else ""
    table = body_structure(lines)[0] if table is None else table
    kind = table.get(index)
    if kind in ("header", "hand"):
        return False  # headers, quoted tables, and indented tables stay for hand edit
    if kind == "data":
        return True
    if line.lstrip().startswith("|"):
        return not DELIMITER.match(following)  # standalone piped row, unless a header
    item = ITEM.match(line)
    if not item:
        return False
    indent = len(item[1])
    later = next((x for x in lines[index + 1:] if x.strip()), "")
    if len(later) - len(later.lstrip()) > indent:
        return False  # a continuation or a child item
    return (not following.strip() or bool(ITEM.match(following) or HEADING.match(following))
            or following.lstrip().startswith("|") or table.get(index + 1) == "header")


def cuttable_subset(lines, candidates):
    """Return the indices in candidates that become one-line entries as cuts peel off."""
    cut, pending = set(), set(candidates)
    while pending:
        kept = [i for i in range(len(lines)) if i not in cut]
        view = [lines[i] for i in kept]
        table = body_structure(view)[0]
        added = {i for pos, i in enumerate(kept)
                 if i in pending and one_line_entry(view, pos, table)}
        if not added:
            break
        cut |= added
        pending -= added
    return cut


def only_names(line, titles):
    """True when the line holds references, these titles and status words, no more."""
    item = ITEM.match(line)
    text = line[item.end():] if item else line
    for title in titles:
        text = re.sub(rf"(?<!\w){re.escape(title)}(?!\w)", " ", text, flags=re.IGNORECASE)
    text = re.sub(rf"\b(?:{'|'.join(STATUS)})\b", " ", REF.sub(" ", text), flags=re.IGNORECASE)
    return not re.search(r"\w", text)


def is_row(line, kind):
    """True for a table line, list item, blockquoted row, or line-start ref/link."""
    if kind in ("header", "data", "hand") or ROW.match(line):
        return True
    depth, inner = unquote(line)
    if depth and ROW.match(inner):
        return True
    text = inner.strip()
    bare = re.sub(r"^[*_]{1,3}", "", text)
    if REF.match(text) or REF.match(bare) or bare.startswith("[#"):
        return True
    link = link_start(bare)
    return bool(link and REF.search(link))


def rows_of(body, repo):
    """(index, line, refs) for each row of a body that names an issue."""
    lines = [x.rstrip("\r") for x in (body or "").split("\n")]
    table, fenced = body_structure(lines)
    for index, line in enumerate(lines):
        if index in fenced or not is_row(line, table.get(index)):
            continue
        named = refs(line, repo)
        if named:
            yield index, line, named
