# Team guide - adding equipment and systems

No code changes are needed for normal additions. Two files matter:

- `library/units.json` - the equipment library (one entry per equipment type)
- `library/systems/<CODE>.json` - one file per standard system

## Add a new equipment type

Copy the closest entry in `units.json` and change it:

```json
"daf": {
  "symbol": "tank",
  "prefix": "DAF",
  "name": "Dissolved air flotation unit",
  "skimmer": true,
  "w": 150,
  "sizing": {"hrt_h": 0.5},
  "instruments": ["LT", "pH"],
  "outputs": [{"kind": "sludge", "to": "Float sludge to holding tank"}]
}
```

Fields:

| Field | Values |
|---|---|
| `symbol` | `tank`, `vessel`, `tower`, `clarifier`, `membrane`, `pump`, `cartridge`, `strainer`, `screen`, `uv`, `hx`, `evaporator`, `dryer`, `press` |
| `prefix` | Tag prefix: T, P, F, CL, UF, RO… numbering is automatic (101, 102…) |
| `name` / `short` | Label (`short` is used inside filter vessels) |
| `sizing` | One of `hrt_h`, `velocity_mh`, `slr_m3m2d`, `flux_lmh`, `head_m`; or give `size` as fixed text |
| `instruments` | Balloon codes; add new codes and their meaning under `_instrument_functions` |
| `outputs` | Side streams drawn downward with a label |
| `dosing` | Chemicals dosed at the inlet |
| Tank extras | `aeration` (adds blower), `agitator`, `media`, `cassette`, `baffles`, `decanter`, `skimmer`, `hopper`, `tall`, `w` (width) |
| Vessel extras | `fill`: `media`, `carbon`, `resin`, `packing`; `duty`: e.g. `1W+1S` draws a standby shadow |
| `flow_factor` | Flow out ÷ flow in (e.g. 0.75 after RO) |

## Add a new standard system

Create `library/systems/<CODE>.json`:

```json
{
  "code": "ETP-DAF",
  "title": "Effluent treatment plant with DAF",
  "trains": [
    {
      "title": "Liquid line",
      "from": "Raw effluent",
      "to": "Treated effluent",
      "steps": [
        {"id": "EQT", "unit": "equalization_tank"},
        {"id": "LP",  "unit": "feed_pump", "name": "Effluent transfer pumps"},
        {"id": "DAF", "unit": "daf", "dosing": ["Coagulant", "Polyelectrolyte"]},
        {"id": "TWT", "unit": "treated_tank"}
      ]
    },
    {
      "title": "Sludge handling", "line": "sludge", "flow_factor": 0.05,
      "from": "Float sludge", "to": "Filtrate to equalization tank",
      "steps": [
        {"id": "SHT", "unit": "sludge_holding_tank"},
        {"id": "SLP", "unit": "sludge_pump"},
        {"id": "FP",  "unit": "filter_press", "dosing": ["Polyelectrolyte"]}
      ]
    }
  ],
  "notes": ["Anything the drawing does not show."]
}
```

- Steps are drawn left to right in the order listed; long trains wrap onto a
  new row with an A/B/C continuation marker.
- Each train gets its own band. `line: "sludge"` draws it in sludge colour.
- `flow_factor` on a train sets its flow as a fraction of plant flow.
- Every step needs a unique `id` so projects can override or remove it.

## Test before sharing

```bash
echo '{"project":"TEST","system":"ETP-DAF","flow_m3d":200}' > test.json
python3 scripts/generate.py test.json test.html
```

Open `test.html`. Or ask Claude: "add a DAF unit and an ETP-DAF system to the
P&ID skill" - it will make the entries, test them and hand back the files.

## Sharing with the team

The skill folder is the team's master copy. After adding units or systems,
re-zip the folder as `ro-pid-generator.skill` and re-upload it, so every
member's Claude uses the same library. Project-only additions can instead live
in a folder next to the project file, listed in `library_dirs`.
