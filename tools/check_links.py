#!/usr/bin/env python3
"""Check that every relative link in the repo's Markdown files resolves.

    python3 tools/check_links.py [ROOT]

Reads every Markdown file git tracks under ROOT (default: the repo this script is in), except the
vendored skills: those skills-lock.json pins, under .agents/skills/<name>/. Skills written in the repo
are checked. A relative link must name a file or directory that exists. If it names a
heading (`file.md#heading` or `#heading`), the target Markdown file must have a heading with that
GitHub anchor, or an explicit `<a id="...">`. Links inside code are ignored, as are links with a scheme
(https:, mailto:) and links starting with /.

Prints one line per broken link, `<file>:<line>: <link>: <what is wrong>`, and exits 1 if there is
any. Standard library only.
"""
import json
import os
import re
import subprocess
import sys
import unicodedata
from urllib.parse import unquote

FENCE = re.compile(r"^\s{0,3}(```|~~~)")
INLINE_CODE = re.compile(r"(`+)(?:(?!\1).)+?\1")
INLINE_LINK = re.compile(r"!?\[(?:[^\[\]]|\[[^\]]*\])*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
REFERENCE_DEF = re.compile(r"^\s{0,3}\[[^\]]+\]:\s*<?(\S+?)>?(?:\s+.*)?$")
HEADING = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
HTML_ANCHOR = re.compile(r"<a\s+(?:id|name)=\"([^\"]+)\"")
SCHEME = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")


def vendored(root):
    """The path prefixes of the vendored skills, from skills-lock.json; none if there is no lock file."""
    try:
        with open(os.path.join(root, "skills-lock.json"), encoding="utf-8") as fh:
            skills = json.load(fh).get("skills", {})
    except FileNotFoundError:
        return ()
    return tuple(f".agents/skills/{name}/" for name in skills)


def tracked_markdown(root):
    out = subprocess.run(["git", "-C", root, "ls-files", "-z", "--", "*.md"],
                         check=True, capture_output=True, text=True).stdout
    skip = vendored(root)
    return sorted(p for p in out.split("\0") if p and not p.startswith(skip))


def lines_outside_code(text, blank_inline_code=True):
    """Yield (line number, line) with fenced blocks dropped and, by default, inline code blanked."""
    fence = None
    for number, line in enumerate(text.splitlines(), 1):
        m = FENCE.match(line)
        if m:
            if fence is None:
                fence = m.group(1)
            elif m.group(1) == fence:
                fence = None
            continue
        if fence is None:
            yield number, INLINE_CODE.sub("", line) if blank_inline_code else line


def slug(heading):
    """The anchor GitHub gives a heading."""
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", heading)  # links keep their text
    text = re.sub(r"<[^>]+>", "", text)  # inline HTML
    text = text.replace("`", "").lower()
    kept = []
    for ch in text:
        if ch in " -_" or ch.isalnum() or unicodedata.category(ch).startswith("M"):
            kept.append(ch)
    return "".join(kept).replace(" ", "-")


def anchors(path, cache={}):
    if path not in cache:
        found, seen = set(), {}
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        for _, line in lines_outside_code(text, blank_inline_code=False):
            m = HEADING.match(line)
            if m:
                base = slug(m.group(2))
                n = seen.get(base, 0)
                seen[base] = n + 1
                found.add(base if n == 0 else f"{base}-{n}")
            found.update(HTML_ANCHOR.findall(line))
        for m in HTML_ANCHOR.finditer(text):
            found.add(m.group(1))
        cache[path] = found
    return cache[path]


def check(root, rel):
    """Return (links checked, problems) for one Markdown file."""
    problems, checked = [], 0
    path = os.path.join(root, rel)
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    for number, line in lines_outside_code(text):
        targets = INLINE_LINK.findall(line)
        m = REFERENCE_DEF.match(line)
        if m:
            targets.append(m.group(1))
        for link in targets:
            if SCHEME.match(link) or link.startswith("/"):
                continue
            checked += 1
            target, _, fragment = link.partition("#")
            target_path = os.path.normpath(os.path.join(os.path.dirname(path), unquote(target))) if target else path
            if not os.path.exists(target_path):
                problems.append(f"{rel}:{number}: {link}: no such file")
                continue
            if fragment and target_path.endswith(".md") and os.path.isfile(target_path):
                if unquote(fragment).lower() not in anchors(target_path):
                    problems.append(f"{rel}:{number}: {link}: no such heading")
    return checked, problems


def main(argv):
    root = argv[1] if len(argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    files = tracked_markdown(root)
    checked, problems = 0, []
    for rel in files:
        n, found = check(root, rel)
        checked += n
        problems += found
    for p in problems:
        print(p)
    print(f"links: {checked} relative links in {len(files)} Markdown files, {len(problems)} broken")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
