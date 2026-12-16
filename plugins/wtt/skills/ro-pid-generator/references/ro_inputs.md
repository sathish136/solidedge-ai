# RO detailed sheet - project inputs (system "RO")

| Key | Type | Default | Notes |
|---|---|---|---|
| `system` | text | - | Must be `RO` |
| `project` | text | `SAMPLE` | Project code, e.g. `WTT-0774` |
| `client` | text | "" | Shown in sheet header |
| `drawing_no` | text | `<project>-PID-001` | |
| `rev` | text | `A` | |
| `permeate_m3h` | number | **required** | Net permeate, m³/h. KLD ÷ 24 ÷ hours factor: 100 KLD at 20 h/day = 5 m³/h |
| `recovery_pct` | number | 75 | Typical: 50 mini RO, 70–75 brackish, 40–45 seawater |
| `feed_tds` | number | 1500 | mg/L, for design basis |
| `source` | text | `Borewell` | Label on raw water inlet |
| `pretreatment` | list | `["MGF","ACF"]` | Order = flow order. Allowed: `MGF`, `ACF`, `SOFTENER`, `IRF` |
| `dosing` | list | `["Antiscalant","SMBS"]` | Any names. `SMBS` adds ORP; `HCl`/`Acid`/`H2SO4` adds pH |
| `array` | list | auto | Vessels per stage, e.g. `[2,1]`, `[4,2]`, `[1]` |
| `elements_per_vessel` | int | 6 | |
| `element_size` | text | `8in` | `4in` sets 80 ft² elements, `8in` 400 ft² |
| `element_area_ft2` | number | by size | Override element area |
| `design_flux_lmh` | number | 15 | Used only when `array` is auto |
| `hpp_bar` | number | 14 | HP pump discharge pressure |
| `standby_feed_pump` | bool | true | Draw 1W+1S feed pumps |
| `cip` | bool | true | Draw CIP skid |
| `permeate_divert` | bool | true | Off-spec divert valves |
| `raw_tank_m3` | number | 1.5 × feed | |
| `product_tank_m3` | number | 1.5 × permeate | |

## Example

```json
{
  "project": "WTT-0774",
  "system": "RO",
  "client": "ABC Industries",
  "rev": "A",
  "permeate_m3h": 10,
  "recovery_pct": 75,
  "feed_tds": 1500,
  "pretreatment": ["MGF", "ACF"],
  "dosing": ["Antiscalant", "SMBS"],
  "array": [2, 1]
}
```
