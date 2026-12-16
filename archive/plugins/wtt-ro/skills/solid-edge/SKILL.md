---
name: solid-edge
description: Use when the user asks to create, model, edit, draw, dimension or export anything in Solid Edge (ST) - parts, plates, holes, assemblies, 2D drawings/drafts, STEP/PDF export - including requests in Tamil/Tanglish like "ST la create pannu".
---

Drive Solid Edge through the `solidedge` MCP tools.

1. Call `get_status`; if Solid Edge is not running, call `start_solid_edge`.
2. Work in millimetres. Parts: `new_document("part")`, then `create_box` / `create_cylinder` for the base, `cut_hole` / `cut_rectangle` for cuts (depth omitted = through all). If a cut fails, retry with `direction="reverse"`.
3. Save every model with `save_document` to `C:\Users\Administrator\solidedge-mcp\output\<name>.par` before making a drawing.
4. Drawings: `create_drawing(model_path)` gives front, top, right and iso views and saves a .dft next to the model.
5. For anything the dedicated tools don't cover, use `run_python` (API units: metres, radians).
6. Report what was created and the saved file paths. If a tool errors, show the error and try one sensible alternative before asking the user.
