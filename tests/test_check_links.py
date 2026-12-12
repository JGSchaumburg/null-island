"""The Markdown link check (tools/check_links.py) on a small git repository."""
import subprocess
import sys
from pathlib import Path

import pytest

CHECK = Path(__file__).resolve().parents[1] / "tools/check_links.py"


@pytest.fixture
def repo(tmp_path):
    def make(files):
        for rel, text in files.items():
            p = tmp_path / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
        subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
        subprocess.run(["git", "-C", str(tmp_path), "add", "-A"], check=True)
        r = subprocess.run([sys.executable, str(CHECK), str(tmp_path)], capture_output=True, text=True)
        return r.returncode, r.stdout.splitlines()
    return make


DOC = "# Doc\n\n## Points near 0, 0\n\n## The `gate` rule\n\n<a id=\"custom\"></a>\n"


def test_links_that_resolve_pass(repo):
    code, out = repo({
        "doc.md": DOC,
        "dir/a.md": "[up](../doc.md) [h](../doc.md#points-near-0-0) [c](../doc.md#the-gate-rule) "
                    "[x](../doc.md#custom) [self](#a) [web](https://example.com/nowhere) ![img](../doc.md)\n\n# A\n",
    })
    assert code == 0, out
    assert out[-1] == "links: 6 relative links in 2 Markdown files, 0 broken"


@pytest.mark.parametrize("link, problem", [
    ("missing.md", "no such file"),
    ("doc.md#no-such-heading", "no such heading"),
])
def test_a_broken_link_fails_with_file_and_line(repo, link, problem):
    code, out = repo({"doc.md": DOC, "b.md": f"text\n\nsee [it]({link})\n"})
    assert code == 1
    assert out[0] == f"b.md:3: {link}: {problem}"


def test_links_in_code_and_in_vendored_skills_are_ignored(repo):
    code, out = repo({
        "c.md": "`[a](missing.md)`\n\n```\n[b](missing.md)\n```\n",
        ".agents/skills/x.md": "[c](missing.md)\n",
    })
    assert code == 0, out
