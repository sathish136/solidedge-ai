"""wtt_design - WTT International design automation as code.

One package for every WTT skill:
  * rules      - the skid / frame / vessel / piping rules from the skills, as data + checks
  * registry   - every script of every skill, found and run by name
  * cli        - `python -m wtt_design ...`

The skills (plugins/wtt/skills/*/SKILL.md) tell Claude WHEN and HOW; this package is the
single place the numbers and checks live, so Claude, the GUI and scripts use the same rules.
"""
from pathlib import Path

__version__ = "1.0.0"

PACKAGE_DIR = Path(__file__).resolve().parent
PLUGIN_ROOT = PACKAGE_DIR.parent
SKILLS_DIR = PLUGIN_ROOT / "skills"
