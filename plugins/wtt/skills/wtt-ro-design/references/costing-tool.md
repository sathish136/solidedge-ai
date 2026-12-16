# WTT RO costing tool (Proposal Costing Module)

Public URL `https://prp.wttint.com` (RO Standard page: `/ro?mode=existing`), server `10.15.5.152`
(Ubuntu 22.04, SSH root; password given in chat, not stored). Two Flask apps run as systemd services:

| Service | Folder | Port | What |
|---|---|---|---|
| `proposal.service` | `/root/proposal` (`app.py`, `new.py`, `ro_standard.py`, `cip.py`, `database.py`) | 5001 (nginx on 80) | Proposal Costing Module: RO Standard, CIP, portfolio, running cost; PostgreSQL `wtt_proposal_costing` (schema `wtt_proposal_costing`, port 5432) |
| `ro90.service` | `/root/ro90` (`app.py`, `pricing.py`) | 5090 | RO70 / RO90 / WaterJet Loom quick proposal generator (price list per 20/60/80/100 KLD), ERPNext `create_ro_proposal` |

## RO Standard flow (what the user calls "upload the sheet, get the equipment list")

1. `POST /api/ro-standard/extract-pdf` (multipart `file`, login required) -> `extract_pdf_data(pdf_bytes)`
   in `ro_standard.py`: pdfplumber text, OCR fallback for outlined IMSDesign PDFs. Result keys:
   `membrane_types`, `membrane_quantities`, `pv_values` (vessel count per stage), `hp_pump_flow`,
   `feed_pressure`, `stage_feed_flows` / `stage_permeate_flows` / `stage_reject_flows`,
   `pressure_vessel_ranges` + `pressure_vessel_details` (bar, by stage), `pump_pressure_ranges` +
   `pump_pressure_details` (HPP / BOOSTER PUMP-n), `pt_io`, `pt_s1_io`.., `EMFM_PERM_S2..4`,
   `proposal_details` (project, raw water flow, plant capacity, TDS, hardness, recovery, `ro_dosing_design`).
2. The page builds the RO Standard Items table (membranes, pressure vessels by PSI model, feed pump,
   high pressure pump, boosters, dosing pumps, instruments, valves, pipes, frames) and prices it through
   ERPNext (`/api/ro-standard/item-prices`, `wtt_module.customization.custom.ro_standard.get_ro_item_prices`,
   pump selectors `calculate_feed_pump_suction/delivery`, `cartridge-filter-outlet`, `electrical-cost`).
3. Saved proposals: `GET /api/proposals`, `GET /api/proposal/<id>`; tables `ro_input`, `ro_standard_item`,
   `ro_standard_item_detail` (columns: description, model_no, item_code, w_qty, sb_qty, ssb_qty, range_value,
   flow, unit_price_inr ...). Login: `POST /api/flutter_login` {username, password} (ERPNext users).

## Saved proposal structure (GET /api/proposal/<id>)

`draft.fixedROSlots.{RO,RRO,RAW_RO,NF}.savedState` (or `draft.existingRO`) holds the RO Standard state:
`attachmentName` (the uploaded sheet), `roType`, `region`, `pdfData` (= extract_pdf_data result),
`lineItems[]` (desc, renamed, modelNo, flow, range, wQty, sbQty, ssbQty, unitPrice, totalPrice,
pricingDetail), `cipGroups[]` (CIP sizing incl. pipe DNs), `pricing`. Rows: MEMBRANE-n, PRESSURE VESSEL
(renamed exactly "PRESSURE VESSEL", modelNo = PSI, one row per stage in order), FEED PUMP, HIGH PRESSURE
PUMP, BOOSTER PUMP-n, RO DOSING PUMP-n, LEVEL TRANSMITTER/FLOAT, ELECTROMAGNETIC FLOWMETER (feed, permeate
per stage), PRESSURE TRANSMITTER / GAUGE (pre-filter and each stage in & out), pH SENSOR, RO PRE-FILTER,
dosing tanks, "Stage n Pressure Vessel In & Out" PIPING SET rows (IN DNxxx / OUT DNxxx), connection sets,
frames. `costing_tool.py from-proposal` maps all of this; `wQty`/`sbQty` are working/standby counts.

## Using it from the design PC

- Credentials: the skill's `.env` (`ERP_USER`, `ERP_PASSWORD`, `WTT_COSTING_URL`, `SSH_HOST/USER/PASSWORD`).
  `costing_tool.py` logs in by itself when the cached cookie (`cache/costing_session.json`) is rejected.
- `scripts/costing_tool.py login/extract/design/proposals/proposal/apply-items` (see SKILL.md).
- OCR on the server takes 25-60 s and occasionally times out ("Tesseract OCR timed out"); the UI retries once.
- Read-only without login (for testing): stream the PDF to the server's Python over SSH and call
  `extract_pdf_data` (no file is written on the server). Remote writes to the server are not allowed
  by the agent's permissions.
- Vessel PSI from the tool: 150 PSI is not in the Solid Edge library, so it is built as Protec 300 PSI.
- Pump parts on the share for the tool's selections: CRN 64-6-2 (WTT-0528 CAD), CRN 32-10 (WTT-0805),
  CRN 15-10 (WTT-0871), CRN 10-16 / CRN 3-27 (RO90), NB 65-200 feed pump and NK 80-200 (WTT-0528).
  Other families fall back to labelled placeholders.

## Verified example (2026-10-27)

WTT-0781 MAIN RO (GM GREENTECH, 2 MLD, 94 %): tool extraction (OCR) = PRO-XR1 90+42, PRO-LF1 18+12,
vessels 15/7/3/2, HPP 100.32 m3/h @ 9.3 bar; items table = vessels 300/150/300/300 PSI, NB 65-200 1+1,
2 x CRN 64-6-2, booster CRN 45-5. Built in Solid Edge as 27 Protec 6E vessels (6 rows x 5 cols),
2 CRN 64 upright, 2 NB 65-200, boosters, headers; 12.1 x 4.9 x 3.3 m.
