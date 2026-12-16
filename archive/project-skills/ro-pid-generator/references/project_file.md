# Project file (one per project)

```json
{
  "project": "WTT-0801",
  "client": "ABC Industries",
  "drawing_no": "WTT-0801-PID-001",
  "rev": "A",
  "system": "STP-MBBR",
  "flow_m3d": 500,
  "hours": 24,
  "quality": {"BOD (mg/L)": ["250", "< 10"], "TSS (mg/L)": ["300", "< 10"]},
  "overrides": {"MBBR": {"sizing": {"hrt_h": 10}}, "TWT": {"name": "Treated water sump"}},
  "remove": ["ACF"],
  "insert_after": {"CCT": [{"id": "UV", "unit": "uv"}]},
  "notes": ["Treated water used for flushing and gardening."]
}
```

| Key | Meaning |
|---|---|
| `system` | A code from `library/systems/` (or `RO` for the detailed RO sheet) |
| `flow_m3d` | Capacity in KLD (m³/day) |
| `hours` | Operating hours/day; design flow = flow_m3d ÷ hours (default 20) |
| `quality` | Optional inlet/outlet table: `{"param": ["inlet", "outlet"]}` |
| `overrides` | Change any step by its `id`: name, sizing, dosing, instruments, outputs, count, duty, size… |
| `remove` | Step ids to leave out |
| `insert_after` | Extra steps after a step id: `{"id": [ {"id": "...", "unit": "..."} ]}` |
| `custom_system` | A whole system written in the project (same shape as a system file) |
| `library_dirs` | Extra library folders, relative to the project file |
| `notes` | Lines added to the Notes section |

Step ids for each system are in its file under `library/systems/`.

Useful override keys for a step:

- `"name": "..."` - label
- `"size": "..."` - fixed size text instead of the computed one
- `"sizing": {"hrt_h": 10}` / `{"velocity_mh": 15}` / `{"slr_m3m2d": 25}` / `{"flux_lmh": 20}` / `{"head_m": 40}`
- `"count": 2` - number of units (sizes per unit)
- `"duty": "1W+1S"` (pumps: `"1W"` draws a single pump)
- `"dosing": ["NaOCl", "..."]` - chemicals dosed at the step inlet
- `"instruments": ["LT", "pH"]`
- `"outputs": [{"kind": "sludge", "to": "To sludge tank"}]` - kinds: sludge, reject, backwash, regen, oil, screenings, condensate, solids, drain, vapour, recycle
- `"flow_factor": 0.75` - flow leaving the step as a fraction of flow entering it (RO recovery)
