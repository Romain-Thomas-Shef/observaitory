"""The skill's folder: its SKILL.md, and scripts that work when the folder is copied alone."""

import re
import sys
import tomllib

import yaml

from pipeline.tests.skills.example import REPOSITORY, SCRIPTS

SKILL = SCRIPTS.parent


def test_skill_md_follows_the_agent_skills_format() -> None:
    text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    front = yaml.safe_load(text.split("---")[1])
    assert front["name"] == SKILL.name
    assert re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", front["name"])
    assert 0 < len(front["description"]) <= 1024
    assert len(front["compatibility"]) <= 500
    assert front["license"] == "MIT"
    assert len(text.splitlines()) < 500
    for link in re.findall(r"\]\((references/[^)]+)\)", text):
        assert (SKILL / link).exists(), link


def script_header(text: str) -> dict:
    block = re.search(r"^# /// script\n((?:#.*\n)+?)# ///$", text, re.M)
    assert block, "no PEP 723 header"
    return tomllib.loads("".join(line[2:] + "\n" for line in block.group(1).splitlines()))


def test_scripts_declare_only_dependencies_of_the_repository() -> None:
    project = tomllib.loads((REPOSITORY / "pyproject.toml").read_text(encoding="utf-8"))
    allowed = {d for d in project["project"]["dependencies"] if d.startswith(("polars", "pyyaml"))}
    for path in SCRIPTS.glob("*.py"):
        if path.name == "obslib.py":
            continue
        header = script_header(path.read_text(encoding="utf-8"))
        assert header["requires-python"] == project["project"]["requires-python"].split(",")[0]
        assert set(header["dependencies"]) <= allowed, path.name


def test_scripts_need_only_the_standard_library_to_start() -> None:
    """Polars and PyYAML are imported inside the functions that use them, so that sync.py and
    search_index.py run with no packages, and the folder works without the pipeline."""
    for path in SCRIPTS.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"^\s*(from|import) pipeline\b", text, re.M), path.name
        imports = set(re.findall(r"^(?:from|import) (\w+)", text, re.M))
        assert imports <= set(sys.stdlib_module_names) | {"obslib"}, path.name
