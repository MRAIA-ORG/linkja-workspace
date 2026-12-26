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
QUOTE = re.compile(r"(?:\s*>)+")
QUOTE_ONE = re.compile(r" {0,3}>")
FENCE = re.compile(r"\s*(?:(`{3,})[^`]*|(~{3,}).*)$")  # an opening fence
ITEM = re.compile(r"(\s*)(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s+)?")  # list marker, checkbox
LIST_MARKER = re.compile(r"[ \t]*(?:[-*+]|\d+[.)])([ \t]+|$)")
HEADING = re.compile(r"\s*#{1,6}\s")
DELIMITER = re.compile(r"\s*\|?[\s:|-]*-[\s:|-]*$")  # under a table header
THEMATIC = re.compile(r"(?:\*(?:\s*\*){2,}|-(?:\s*-){2,}|_(?:\s*_){2,})$")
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


def unquote(line):
    """Return (quote_depth, inner_text) after leading blockquote markers."""
    match = QUOTE.match(line)
    if not match:
        return 0, line
    inner = line[match.end():]
    return match[0].count(">"), inner[1:] if inner.startswith(" ") else inner


def unquote_n(line, count):
    """Strip count leading quote markers (0-3 spaces each), or return None."""
    rest = line
    for _ in range(count):
        match = QUOTE_ONE.match(rest)
        if not match:
            return None
        rest = rest[match.end():]
        if rest.startswith(" "):
            rest = rest[1:]
    return rest


def indent_cols(line):
    """Leading spaces and tabs in columns (4-column tab stops)."""
    expanded = line.expandtabs(4)
    return len(expanded) - len(expanded.lstrip(" "))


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
    fence, fence_depth, fence_col, list_cols = "", 0, 0, []
    in_indented_code, indented_base, indented_quote_depth = False, 0, 0
    in_table, table_depth, table_hand = False, 0, False
    prev_para_depth = None
    for i, line in enumerate(lines):
        if in_indented_code:
            rest_ind = unquote_n(line, indented_quote_depth)
            if rest_ind is not None and (not rest_ind.strip()
                                         or indent_cols(rest_ind) - indented_base >= 4):
                fenced.add(i)
                in_table, prev_para_depth = False, None
                continue
            in_indented_code = False
        if fence:
            rest_f = unquote_n(line, fence_depth)
            if rest_f is not None:
                f_text, f_col = rest_f.strip(), indent_cols(rest_f)
                if not f_text or f_col >= fence_col:
                    fenced.add(i)
                    in_table, prev_para_depth = False, None
                    if (f_col - fence_col < 4
                            and f_text.startswith(fence) and not f_text.strip(fence[0])):
                        fence = ""
                    continue
            fence = ""  # blockquote or list item ended, closing its fence
        depth, inner = unquote(line)
        text, col = inner.strip(), indent_cols(inner)
        target_base = next((c for d, c in reversed(list_cols) if d == depth and c <= col), 0)
        lazy = (prev_para_depth == depth and bool(text)
                and not (col - target_base < 4
                         and (THEMATIC.match(text) or HEADING.match(inner)
                              or LIST_MARKER.match(inner) or FENCE.match(inner))))
        while list_cols and (list_cols[-1][0] > depth
                             or (text and not lazy and list_cols[-1][0] == depth
                                 and col < list_cols[-1][1])):
            list_cols.pop()
        base = list_cols[-1][1] if list_cols and list_cols[-1][0] == depth else 0
        thematic = col - base < 4 and bool(THEMATIC.match(text))
        rest, rest_col = inner, col
        while not thematic and rest_col - base < 4:
            marker = LIST_MARKER.match(rest)
            if not marker:
                break
            prefix = len(rest[:marker.start(1)].expandtabs(4))
            end = len(rest[:marker.end()].expandtabs(4))
            base = end if 1 <= end - prefix <= 4 else prefix + 1
            list_cols.append((depth, base))
            rest = " " * end + rest[marker.end():]
            rest_col = indent_cols(rest)
            thematic = rest_col - base < 4 and bool(THEMATIC.match(rest.strip()))
        opening = FENCE.match(rest)
        if opening:
            in_table, prev_para_depth = False, None
            if rest_col - base < 4:
                fence, fence_depth, fence_col = opening[1] or opening[2], depth, base
            else:
                in_indented_code, indented_base, indented_quote_depth = True, base, depth
            fenced.add(i)
            continue
        if in_table:
            if (depth == table_depth and text and not thematic and not HEADING.match(inner)
                    and not ITEM.match(inner)
                    and ("|" in inner or not DELIMITER.match(inner))):
                if "|" in inner:
                    kinds[i] = "hand" if table_hand or col >= 4 else "data"
                prev_para_depth = None
                continue
            in_table = False
        if i + 1 < len(lines) and "|" in inner:
            next_depth, next_inner = unquote(lines[i + 1])
            if (next_depth == depth and not HEADING.match(inner) and not ITEM.match(inner)
                    and not DELIMITER.match(inner) and is_table_delimiter(inner, next_inner)):
                kinds[i] = "hand" if depth or col >= 4 else "header"
                prev_para_depth = None
                continue
        if i > 0 and kinds.get(i - 1) in ("header", "hand") and DELIMITER.match(inner):
            prev_depth, prev_inner = unquote(lines[i - 1])
            if prev_depth == depth and is_table_delimiter(prev_inner, inner):
                in_table, table_depth = True, depth
                table_hand = kinds[i - 1] == "hand"
                prev_para_depth = None
                continue
        prev_para_depth = (depth if rest.strip() and not thematic and not HEADING.match(inner)
                           else None)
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
