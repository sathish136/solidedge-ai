# WTT-Claude-Code - all WTT skills as code

Export of every WTT skill from the Claude account (16-12-2026), laid out for Claude Code / Claude in the IDE.

## Install on the PC
1. Unzip to e.g. `D:\WTT-Claude-Code`, then `git init` and commit (recommended).
2. Open the folder in VS Code / your IDE with Claude Code, or run `claude` in it.
   The 7 project skills in `.claude/skills/` load automatically.
3. Install the plugins (Solid Edge MCP server + plugin skills) - in Claude Code:
   ```
   /plugin marketplace add D:\WTT-Claude-Code
   /plugin install wtt-ro@wtt-local
   ```
   Install `solidedge@wtt-local` only if you need it alone - `wtt-ro` already includes the same server.
4. On a different PC, fix the Python path in `plugins/wtt-ro/.mcp.json`.
5. Copy `.env` (ERP / API keys) into `plugins/wtt-ro/skills/wtt-ro-design/` on the PC - it was never in the export.
   Run `/skills` and `/mcp` in Claude Code to check everything loaded.

## What is inside (12 skills, nothing left out)
| Skill | Where | Files |
|---|---|---|
| wtt-ro-skid-builder | .claude/skills | SKILL.md (newest, 189 lines) |
| st-piping-skill | .claude/skills | SKILL.md, references, scripts, agents (newest) |
| ro-pv-frame-builder | .claude/skills | SKILL.md + 6 scripts |
| ro-pressure-vessel-generator | .claude/skills | SKILL.md + 3 scripts |
| ro-skid-3d-inputs | .claude/skills | SKILL.md |
| ro-pid-generator | .claude/skills | SKILL.md, library, projects, scripts, references |
| wtt-civil-ga | .claude/skills | SKILL.md, scripts, DWG templates, references, example |
| wtt-ro-design | plugins/wtt-ro | SKILL.md, ~150 scripts, templates, assets, references |
| wtt-ro-skid-builder (older, 170 lines) | plugins/wtt-ro | SKILL.md |
| solid-edge-xpresroute (older st-piping) | plugins/wtt-ro | SKILL.md, references |
| solid-edge | plugins/wtt-ro and plugins/solidedge | SKILL.md (identical) |
| MCP server `solidedge` | plugins/*/servers/server.py | identical in both plugins |

### Duplicates to clean up later
- `wtt-ro-skid-builder`: project copy is newer (adds the WTT-0774 (09) build method). Consider replacing the plugin copy with it.
- `st-piping-skill` = newer `solid-edge-xpresroute` (more rules + scripts). Merge into one.
- `solidedge` plugin is replaced by `wtt-ro`.

Generic Anthropic skills (docx, xlsx, pptx, pdf, browser, etc.) are not included - they are built in.
