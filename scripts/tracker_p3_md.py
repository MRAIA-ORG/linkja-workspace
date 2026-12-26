"""Pure Markdown scanning helpers for tracker_p3.py.

Finds issue references, fenced code blocks, tables, list items, and cuttable
one-line P3 entries in issue bodies without making GitHub API calls.
"""
import re

END = r"(?![A-Za-z0-9]|_+[A-Za-z0-9])"  # lets closing _ emphasis end a ref, not _word
REPO = r"(?:[\w.-]+/)?(?=[\w.-]*[A-Za-z0-9])[\w.-]*\w"  # repo or owner/repo, not only _
REF = re.compile(
    rf"https://github\.com/([\w.-]+/[\w.-]+)/issues/(\d+){END}"
    rf"|(?<![\w&/#.-])(_{{1,3}})(?:({REPO})#|#|[Gg][Hh]-)(\d+)\3{END}"
    rf"|(?<![\w&/#.-])({REPO})#(\d+){END}"  # repo#N, owner/repo#N
    rf"|(?<![\w&/#.-])_{{0,3}}(?:#|[Gg][Hh]-)(\d+){END}"  # #N and GH-N
)
ROW = re.compile(r"\s*(?:\||[-*+]\s|\d+[.)]\s)")
QUOTE = re.compile(r"(?:\s*>)+")
LINK_START = re.compile(r"\[(?:[^\[\]]|\[[^\[\]]*\])+\]\([^)]+\)")  # allows [nested] text
FENCE = re.compile(r"\s*(?:(`{3,})[^`]*|(~{3,}).*)$")  # an opening fence
ITEM = re.compile(r"(\s*)(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s+)?")  # list marker, checkbox
HEADING = re.compile(r"\s*#{1,6}\s")
DELIMITER = re.compile(r"\s*\|?[\s:|-]*-[\s:|-]*$")  # under a table header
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
             else (full_name(m[6], repo), int(m[7])) if m[6]
             else (repo, int(m[8]))
             for m in REF.finditer(line)]
    return list(dict.fromkeys(found))


def unquote(line):
    """Return (quote_depth, inner_text) after leading blockquote markers."""
    match = QUOTE.match(line)
    if not match:
        return 0, line
    inner = line[match.end():]
    return match[0].count(">"), inner[1:] if inner.startswith(" ") else inner


def is_indented(line):
    """True when line starts with a tab or 4+ spaces."""
    return line.startswith("\t") or len(line) - len(line.lstrip(" ")) >= 4


def is_table_delimiter(header, following):
    """True when following is a table delimiter row for header."""
    if not DELIMITER.match(following):
        return False
    return header.lstrip().startswith("|") or "|" in following


def body_structure(lines):
    """Return (table_kinds, fenced_indices), honoring quoted fences and tables."""
    kinds, fenced = {}, set()
    fence, fence_depth = "", 0
    in_table, table_depth, table_hand = False, 0, False
    for i, line in enumerate(lines):
        depth, inner = unquote(line)
        text = inner.strip()
        if fence:
            if depth >= fence_depth:
                fenced.add(i)
                in_table = False
                if depth == fence_depth and text.startswith(fence) and not text.strip(fence[0]):
                    fence = ""
                continue
            fence = ""  # blockquote ended, closing its fence
        opening = FENCE.match(inner)
        if opening:
            fence, fence_depth, in_table = opening[1] or opening[2], depth, False
            fenced.add(i)
            continue
        if in_table:
            if (depth == table_depth and text and not HEADING.match(inner)
                    and not ITEM.match(inner)
                    and ("|" in inner or not DELIMITER.match(inner))):
                if "|" in inner:
                    kinds[i] = "hand" if table_hand or is_indented(inner) else "data"
                continue
            in_table = False
        if i + 1 < len(lines) and "|" in inner:
            next_depth, next_inner = unquote(lines[i + 1])
            if (next_depth == depth and not HEADING.match(inner) and not ITEM.match(inner)
                    and not DELIMITER.match(inner) and is_table_delimiter(inner, next_inner)):
                kinds[i] = "hand" if depth or is_indented(inner) else "header"
                continue
        if i > 0 and kinds.get(i - 1) in ("header", "hand") and DELIMITER.match(inner):
            prev_depth, prev_inner = unquote(lines[i - 1])
            if prev_depth == depth and is_table_delimiter(prev_inner, inner):
                in_table, table_depth = True, depth
                table_hand = kinds[i - 1] == "hand"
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
    link = LINK_START.match(bare)
    return bool(link and REF.search(link[0]))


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
