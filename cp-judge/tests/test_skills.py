import re
from pathlib import Path

import pytest

SK = Path(__file__).parent.parent / "skills"
NAMES = ["cpj-tao-bai", "cpj-sinh-test", "cpj-ly-thuyet", "cpj-tim-bai"]


def front(text):
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    assert m, "thiếu frontmatter"
    return dict(line.split(":", 1) for line in m.group(1).splitlines() if ":" in line)


@pytest.mark.parametrize("name", NAMES)
def test_skills_frontmatter(name):
    fm = front((SK / name / "SKILL.md").read_text(encoding="utf-8"))
    assert fm["name"].strip() == name
    assert len(fm["description"].strip()) > 40


@pytest.mark.parametrize("name", ["cpj-tao-bai", "cpj-sinh-test"])
def test_skills_forbid_out(name):
    t = (SK / name / "SKILL.md").read_text(encoding="utf-8")
    assert re.search(r"(KHÔNG|không) (được )?(tự )?viết.*\.out", t)
    assert "cpj verify" in t and "cpj gentest" in t
