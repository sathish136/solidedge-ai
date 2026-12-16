# WTT-RO plugin

One plugin for WTT RO skid work in Solid Edge 2026 (ST).

## Skills
| Skill | Use |
|---|---|
| solid-edge | Basic Solid Edge control from chat: parts, holes, drawings, export (MCP tools below). |
| wtt-ro-skid-builder | WTT RO Skid Builder GUI / exe, editable (06) model method, GUI driver, rules, 3-designer workflow, WTT-0774 history. |
| wtt-ro-design | RO sizing, closest existing design on the share, complete skid 3D build (se_build / ro_train_piping), GA, BOM, MR. |
| solid-edge-xpresroute | XpresRoute piping and tubing: 3D sketches, routes, fittings with mates, nozzles, BOM, cut lists. |

## MCP server
`solidedge` - `servers/server.py`, run by the PC's Python 3.10
(`C:\Users\Administrator\AppData\Local\Programs\Python\Python310\python.exe`). Needs pywin32 and Solid Edge on the PC.
On another PC change that path in `.mcp.json`.

## Not included (stay on each PC)
- `wtt-ro-design`: `.env` (API key), `cache` (share / asm indexes, rebuilt on the PC), `ui` web app source,
  `docs` screenshots, `.git`, `node_modules`.
- `Documents\api` (skid + pipeapi scripts, WTT RO Skid Builder.exe), WTT Piping Tools, the WTT library on the share.

## Replaces
The separate `solidedge` plugin - remove it after installing this one so the Solid Edge tools are not listed twice.
