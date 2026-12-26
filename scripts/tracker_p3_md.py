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
LIST_MARKER = re.compile(r"[ \t]*(?:[-*+]|(\d{1,9})[.)])([ \t]+|$)")
HEADING = re.compile(r"\s*#{1,6}(?:\s|$)")
DELIMITER = re.compile(r"\s*\|?[\s:|-]*-[\s:|-]*$")  # under a table header
THEMATIC = re.compile(r"(?:\*(?:\s*\*){2,}|-(?:\s*-){2,}|_(?:\s*_){2,})$")
SETEXT = re.compile(r" {0,3}(?:=+|-+)\s*$")
HTML_RULES = (
    (re.compile(r" {0,3}<(?:pre|script|style|textarea)(?:[\s>]|$)", re.I),
     re.compile(r"</(?:pre|script|style|textarea)>", re.I)),
    (re.compile(r" {0,3}<!--"), re.compile(r"-->")),
    (re.compile(r" {0,3}<\?"), re.compile(r"\?>")),
    (re.compile(r" {0,3}<![A-Za-z]"), re.compile(r">")),
    (re.compile(r" {0,3}<!\[CDATA\["), re.compile(r"\]\]>")),
    (re.compile(
        r" {0,3}</?(?:address|article|aside|base|basefont|blockquote|body|caption|"
        r"center|col|colgroup|dd|details|dialog|dir|div|dl|dt|fieldset|figcaption|"
        r"figure|footer|form|frame|frameset|h[1-6]|head|header|hr|html|iframe|legend|"
        r"li|link|main|menu|menuitem|nav|noframes|ol|optgroup|option|p|param|pre|"
        r"script|search|section|style|summary|table|tbody|td|textarea|tfoot|th|thead|"
        r"title|tr|track|ul)(?:[\s>]|/>|$)", re.I), "blank"),
)
HTML_TAG = re.compile(
    r" {0,3}(?:<[A-Za-z][A-Za-z0-9-]*"
    r"(?:[ \t]+[A-Za-z_:][A-Za-z0-9_.:-]*"
    r"(?:[ \t]*=[ \t]*(?:[^\s\"'=<>`]+|'[^']*'|\"[^\"]*\"))?)*"
    r"[ \t]*/?>|</[A-Za-z][A-Za-z0-9-]*[ \t]*>)[ \t]*$"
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
    rest = line.expandtabs(4)[match.end():]
    return rest[1:] if rest.startswith(" ") else rest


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
    expanded = line.expandtabs(4)
    if len(expanded) - len(expanded.lstrip(" ")) < count:
        return None
    return expanded[count:]


def match_containers(line, containers):
    """Match active quote and list containers in order. Return (kept, rest)."""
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


def html_block_end(line, in_para=False):
    """Return closing rule for a CommonMark HTML block start line, or None."""
    for start_re, end_rule in HTML_RULES:
        if start_re.match(line):
            return end_rule
    if not in_para and HTML_TAG.match(line):
        return "blank"
    return None


def list_marker_can_open(rest, interrupting):
    """Parse a leading list marker, returning (width, tail) or None."""
    expanded = rest.expandtabs(4)
    marker = LIST_MARKER.match(expanded)
    if not marker:
        return None
    prefix, end = marker.start(2), marker.end()
    width = end if 1 <= end - prefix <= 4 else prefix + 1
    tail = " " * (end - width) + expanded[end:]
    if interrupting and (not tail.strip() or (marker[1] is not None and int(marker[1]) != 1)):
        return None  # only non-empty bullets or '1.' can interrupt a paragraph
    return width, tail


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
    if "|" in following:
        return True
    return header.lstrip().startswith("|") and ":" in following and bool(re.match(r" {0,3}:?-+:?\s*$", following))


def body_structure(lines):
    """Return (table_kinds, fenced_indices), honoring quoted/list fences and tables."""
    kinds, fenced = {}, set()
    containers = []
    fence, fence_containers = "", []
    in_indented_code, indented_containers, indented_hand = False, [], False
    html_end, html_containers = None, []
    in_table, table_containers, table_hand, prev_header = False, [], False, None
    prev_para = False
    for i, line in enumerate(lines):
        if in_indented_code:
            kept, rest = match_containers(line, indented_containers)
            if len(kept) == len(indented_containers) and (not rest.strip() or indent_cols(rest) >= 4):
                if indented_hand:
                    kinds[i] = "hand"
                else:
                    fenced.add(i)
                in_table, prev_para, prev_header = False, False, None
                continue
            in_indented_code, indented_hand = False, False
        if fence:
            kept, rest = match_containers(line, fence_containers)
            if len(kept) == len(fence_containers):
                fenced.add(i)
                in_table, prev_para, prev_header = False, False, None
                f_text, f_col = rest.strip(), indent_cols(rest)
                if f_col < 4 and f_text.startswith(fence) and not f_text.strip(fence[0]):
                    fence = ""
                continue
            fence = ""  # blockquote or list item ended, closing its fence
        if html_end is not None:
            kept, rest = match_containers(line, html_containers)
            if len(kept) == len(html_containers):
                if html_end == "blank":
                    if not rest.strip():
                        html_end, containers = None, kept
                        in_table, prev_para, prev_header = False, False, None
                        continue
                elif html_end.search(rest):
                    html_end = None
                kinds[i] = "html"
                in_table, prev_para, prev_header = False, False, None
                continue
            html_end = None
        kept, rest = match_containers(line, containers)
        text, col = rest.strip(), indent_cols(rest)
        is_block_start = col < 4 and bool(
            THEMATIC.match(text) or HEADING.match(rest) or FENCE.match(rest)
            or QUOTE_ONE.match(rest) or html_block_end(rest, False) is not None
            or list_marker_can_open(rest, False) is not None
        )
        lazy = len(kept) < len(containers) and prev_para and bool(text) and not is_block_start
        opened_new = False
        if lazy:
            containers = [(k, w, False) for k, w, _ in containers]
        else:
            if len(kept) < len(containers):
                prev_para = False
            containers = kept
            while rest.strip() and indent_cols(rest) < 4:
                if THEMATIC.match(rest.strip()) or (prev_para and SETEXT.match(rest)):
                    break
                nxt = strip_quote(rest)
                if nxt is not None:
                    containers.append(("quote", 0, False))
                    rest, prev_para, opened_new = nxt, False, True
                    continue
                parsed = list_marker_can_open(rest, prev_para)
                if parsed is None:
                    break
                width, tail = parsed
                containers.append(("list", width, not tail.strip()))
                rest, prev_para, opened_new = tail, False, True
        text, col = rest.strip(), indent_cols(rest)
        thematic = col < 4 and bool(THEMATIC.match(text))
        if not lazy and prev_para and col < 4 and SETEXT.match(rest):
            in_table, prev_para, prev_header = False, False, None
            continue
        if not lazy and col < 4:
            end_rule = html_block_end(rest, prev_para)
            if end_rule is not None:
                kinds[i] = "html"
                if end_rule == "blank" or not end_rule.search(rest):
                    html_end, html_containers = end_rule, list(containers)
                in_table, prev_para, prev_header = False, False, None
                continue
        opening = FENCE.match(rest) if not lazy else None
        if opening:
            after_para = prev_para
            in_table, prev_para, prev_header = False, False, None
            if col < 4:
                fence, fence_containers = opening[1] or opening[2], list(containers)
                fenced.add(i)
            else:
                in_indented_code, indented_containers, indented_hand = True, list(containers), after_para
                if indented_hand:
                    kinds[i] = "hand"
                else:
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
        if lazy and has_quote and line.lstrip().startswith("|"):
            kinds[i] = "hand"
        prev_header = None
        if not text:
            prev_para = False
        elif col >= 4:
            if not opened_new and ROW.match(line):
                kinds[i] = "indented"
            prev_para = prev_para and not opened_new
        else:
            if not opened_new and not thematic and ITEM.match(rest):
                kinds[i] = "para"
            prev_para = not thematic and not HEADING.match(rest)
    return kinds, fenced


def one_line_entry(lines, index, table=None):
    """True for a table data row or a list item that no other line belongs to."""
    line = lines[index]
    following = lines[index + 1] if index + 1 < len(lines) else ""
    table = body_structure(lines)[0] if table is None else table
    kind = table.get(index)
    if kind in ("header", "hand", "html", "indented", "para"):
        return False  # headers, quoted/indented tables, indented/para rows, and HTML blocks stay uncut
    if kind == "data":
        return True
    if line.lstrip().startswith("|"):
        return not DELIMITER.match(following)  # standalone piped row, unless a header
    if not ITEM.match(line):
        return False
    indent = indent_cols(line)
    later = next((x for x in lines[index + 1:] if x.strip()), "")
    if indent_cols(later) > indent:
        return False  # a continuation or a child item
    return (not following.strip()
            or bool((ITEM.match(following) and table.get(index + 1) != "para") or HEADING.match(following))
            or following.lstrip().startswith("|") or table.get(index + 1) == "header")


def cuttable_subset(lines, candidates):
    """Return the indices in candidates that become one-line entries as cuts peel off."""
    first = body_structure(lines)[0] if candidates else {}
    cut = set()
    pending = {i for i in candidates if first.get(i) not in ("html", "hand")}
    while pending:
        kept = [i for i in range(len(lines)) if i not in cut]
        view = [lines[i] for i in kept]
        table = first if not cut else body_structure(view)[0]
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
    depth, inner = unquote(line.lstrip())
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
