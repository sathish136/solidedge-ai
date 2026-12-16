"""Every script of every WTT skill, found and run by name.

Scripts stay in their skill's scripts/ folder (their own imports keep working); this module
finds them, describes them (first docstring line) and runs them with the right folder on sys.path.
"""
from __future__ import annotations

import ast
import os
import subprocess
import warnings
import sys
from dataclasses import dataclass
from pathlib import Path

from . import SKILLS_DIR

SKIP_DIRS = {"__pycache__", "_before_otherpc_20-11-2026"}


@dataclass
class Tool:
    skill: str
    name: str          # script stem, e.g. ro_sizing
    path: Path
    summary: str

    @property
    def ref(self) -> str:
        return f"{self.skill}/{self.name}"


def _doc(path: Path) -> str:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
        doc = ast.get_docstring(tree) or ""
    except SyntaxError:
        return "(syntax error - check the script)"
    return doc.strip().splitlines()[0][:110] if doc.strip() else ""


def skills() -> list[Path]:
    return sorted(p.parent for p in SKILLS_DIR.glob("*/SKILL.md"))


def tools(skill: str | None = None, with_doc: bool = True) -> list[Tool]:
    out = []
    for sdir in skills():
        if skill and sdir.name != skill:
            continue
        scripts = sdir / "scripts"
        if not scripts.is_dir():
            continue
        for py in sorted(scripts.rglob("*.py")):
            if SKIP_DIRS & set(py.relative_to(scripts).parts):
                continue
            out.append(Tool(sdir.name, py.stem, py, _doc(py) if with_doc else ""))
    return out


def find(ref: str) -> Tool:
    """'skill/script' or just 'script' (must be unique)."""
    skill, _, name = ref.rpartition("/")
    name = name.removesuffix(".py")
    hits = [t for t in tools(skill or None, with_doc=False) if t.name == name]
    if not hits:
        raise SystemExit(f"no script '{ref}'. Try: python -m wtt_design tools")
    if len(hits) > 1:
        raise SystemExit(f"'{name}' is in several skills - use one of: " + ", ".join(t.ref for t in hits))
    return hits[0]


def run(ref: str, args: list[str], python: str | None = None) -> int:
    """Run a skill script with its own folder first on sys.path (cwd unchanged, so relative job paths work)."""
    t = find(ref)
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(t.path.parent), env.get("PYTHONPATH", "")]))
    env.setdefault("PYTHONIOENCODING", "utf-8")
    cmd = [python or sys.executable, "-u", str(t.path), *args]
    return subprocess.call(cmd, env=env)


def duplicates() -> dict[str, list[Tool]]:
    by: dict[str, list[Tool]] = {}
    for t in tools(with_doc=False):
        by.setdefault(t.name, []).append(t)
    return {k: v for k, v in by.items() if len(v) > 1}
