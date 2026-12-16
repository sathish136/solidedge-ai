"""Client for WTT's RO costing tool (Proposal App on http://10.15.5.152:5001).

The costing tool already does what the user described: upload an IMSDesign projection
PDF (RO Standard page), pick the needed instruments, and it produces the priced item
list.  This client lets the design agent reuse that:

    python -I costing_tool.py login --user <erp user> --password <pwd>          # stores a session cookie
    python -I costing_tool.py extract "<projection>.pdf" --out extract.json      # /api/ro-standard/extract-pdf
    python -I costing_tool.py proposals                                          # saved proposals
    python -I costing_tool.py proposal <id> --out proposal.json                  # saved RO standard items
    python -I costing_tool.py pdf <id> --out-dir <folder>                        # the tool's proposal PDF (/api/new/generate_pdf/<id>)
    python -I costing_tool.py design extract.json --out design.json [--project WTT-1234] [--kld 100]

`design` converts the costing tool's extraction (membrane types/quantities, PV ranges,
pump ranges, stage flows, PT/EMFM counts, dosing design) into the design JSON that
se_build.py builds in Solid Edge, so the 3D follows the costing tool's element list.
"""
import argparse
import json
import os
import re
import sys

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ro_sizing as rs  # noqa: E402

SKILL_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_FILE = os.path.join(SKILL_ROOT, ".env")


def load_env(path=ENV_FILE):
    """KEY=value lines from the skill's .env (ERP_USER, ERP_PASSWORD, WTT_COSTING_URL, SSH_*); no dependency."""
    env = {}
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    except OSError:
        pass
    return env


ENV = load_env()
BASE = os.environ.get("WTT_COSTING_URL") or ENV.get("WTT_COSTING_URL") or "http://10.15.5.152:5001"
COOKIE = os.path.join(SKILL_ROOT, "cache", "costing_session.json")
_USER = {}          # last login response's user block (full name), for the UI
# Design Studio's own application key for the Proposal server (design_studio_api.py there, added 2026-11-20 when the
# server started requiring the ERP role "PRP Access" for people). With the key, proposals are read as the application,
# not as a person; without it the old ERP-user session is used.
DS_KEY = (os.environ.get("DESIGN_STUDIO_API_KEY") or ENV.get("DESIGN_STUDIO_API_KEY") or "").strip()
ERP_URL = (os.environ.get("ERPNEXT_BASE_URL") or ENV.get("ERPNEXT_BASE_URL") or "https://erp.wttint.com").rstrip("/")
_DS_MAP = ((r"^/api/proposals(?=$|\?)", "/api/design-studio/proposals"),
           (r"^/api/proposal/", "/api/design-studio/proposal/"),
           (r"^/api/new/generate_pdf/", "/api/design-studio/generate_pdf/"),
           (r"^/api/ro-standard/extract-pdf$", "/api/design-studio/extract-pdf"))


def _ds(path):
    """(url, headers) for the application route of `path`, or None when there is no key / no such route."""
    if not DS_KEY:
        return None
    for pat, rep in _DS_MAP:
        if re.match(pat, path):
            return f"{BASE}{re.sub(pat, rep, path, count=1)}", {"X-Design-Studio-Key": DS_KEY}
    return None


def session():
    s = requests.Session()
    try:
        with open(COOKIE, encoding="utf-8") as f:
            s.cookies.update(json.load(f))
    except Exception:
        pass
    return s


def login(user=None, password=None):
    user = user or ENV.get("ERP_USER")
    password = password or ENV.get("ERP_PASSWORD")
    if not user or not password:
        raise RuntimeError("no ERP credentials: put ERP_USER / ERP_PASSWORD in the skill's .env")
    s = requests.Session()
    r = s.post(f"{BASE}/api/flutter_login", json={"username": user, "password": password}, timeout=60)
    r.raise_for_status()
    j = r.json()
    if not j.get("success"):
        raise RuntimeError(f"costing tool login refused: {str(j)[:120]}")
    os.makedirs(os.path.dirname(COOKIE), exist_ok=True)
    with open(COOKIE, "w", encoding="utf-8") as f:
        json.dump(requests.utils.dict_from_cookiejar(s.cookies), f)
    _USER.update(j.get("user") or {})
    return j


def verify_user(user, password):
    """Check a person's ERP credentials for the Design Studio sign-in, directly against ERPNext (the same
    flutter_login the Proposal app uses), so signing in to Design Studio needs a valid ERP staff account
    but not the Proposal Module's "PRP Access" role. Returns {full_name, name} or raises."""
    if not user or not password:
        raise RuntimeError("enter user and password")
    try:
        r = requests.post(f"{ERP_URL}/api/method/wtt_module.customization.custom.web_app.flutter_login",
                          json={"username": user, "password": password}, timeout=60)
    except requests.RequestException as ex:
        raise RuntimeError(f"ERP not reachable: {str(ex)[:80]}")
    if r.status_code in (400, 401, 403, 417):
        raise RuntimeError("Wrong user or password")
    r.raise_for_status()
    j = r.json()
    m = j.get("message")
    if isinstance(m, str):
        import ast
        try:
            m = ast.literal_eval(m)
        except (ValueError, SyntaxError):
            m = {}
    m = m if isinstance(m, dict) else {}
    if str(m.get("success_key")).strip().lower() not in ("1", "true"):
        raise RuntimeError("Wrong user or password")
    if str(m.get("user_type") or j.get("user_type") or "").strip().lower() == "website user":
        raise RuntimeError("customer accounts cannot sign in to Design Studio")
    name = str(j.get("full_name") or m.get("full_name") or user).strip()
    return {"full_name": name, "name": m.get("username") or user}


def _needs_login(r):
    return r.status_code in (401, 302) or "login" in r.headers.get("Location", "")


def ensure_login():
    """True when the cached session works; otherwise logs in with the .env credentials."""
    if DS_KEY:                  # application key: no person session needed
        _USER.setdefault("full_name", "Design Studio")
        return True
    try:
        r = session().get(f"{BASE}/api/proposals", timeout=20, allow_redirects=False)
        if r.status_code == 200:
            return True
    except requests.RequestException:
        pass
    login()
    return True


def _get(path, timeout):
    m = re.match(r"^/api/proposal/((?:MAN|ERPDS)-[^/?#]+)", path, re.I)
    if m:                       # a manual project typed in Design Studio, answered in the proposal's shape
        import manual_project
        return manual_project.proposal(m.group(1))
    ds = _ds(path)
    if ds:
        r = requests.get(ds[0], headers=ds[1], timeout=timeout)
        r.raise_for_status()
        return r.json()
    r = session().get(f"{BASE}{path}", timeout=timeout, allow_redirects=False)
    if _needs_login(r):
        login()
        r = session().get(f"{BASE}{path}", timeout=timeout, allow_redirects=False)
    r.raise_for_status()
    return r.json()


def extract(pdf_path):
    ds = _ds("/api/ro-standard/extract-pdf")

    def post():
        with open(pdf_path, "rb") as f:
            files = {"file": (os.path.basename(pdf_path), f, "application/pdf")}
            if ds:
                return requests.post(ds[0], headers=ds[1], files=files, timeout=300)
            return session().post(f"{BASE}/api/ro-standard/extract-pdf", files=files, timeout=300, allow_redirects=False)
    r = post()
    if not ds and _needs_login(r):
        login()
        r = post()
    if r.status_code == 400:
        try:
            raise RuntimeError(f"extraction failed: {r.json().get('error')}")
        except ValueError:
            pass
    r.raise_for_status()
    j = r.json()
    if not j.get("success"):
        raise RuntimeError(f"extraction failed: {j.get('error')}")
    return j["data"]


def proposals():
    return _get("/api/proposals", 60)


def proposal(pid):
    return _get(f"/api/proposal/{pid}", 120)


def proposal_pdf(pid, out_dir):
    """The costing tool's own techno-commercial proposal PDF (the "Download PDF" of a saved New Proposal,
    GET /api/new/generate_pdf/<id>, same on https://prp.wttint.com). Saved under the tool's file name
    (WTT_<id>_Rev_<n>_UPDATED.pdf); returns the path."""
    ds = _ds(f"/api/new/generate_pdf/{pid}")

    def get():
        if ds:
            return requests.get(ds[0], headers=ds[1], timeout=600)
        return session().get(f"{BASE}/api/new/generate_pdf/{pid}", timeout=600, allow_redirects=False)
    r = get()
    if not ds and _needs_login(r):
        login()
        r = get()
    r.raise_for_status()
    if r.content[:4] != b"%PDF":
        raise RuntimeError(f"costing tool did not return a PDF for {pid}: {r.text[:200]}")
    m = re.search(r"filename\*?=(?:UTF-8'')?\"?([^\";]+)", r.headers.get("Content-Disposition") or "")
    name = (m.group(1) if m else f"WTT_Proposal_{pid}.pdf").strip()
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, name)
    with open(out, "wb") as fh:
        fh.write(r.content)
    return out


def _num(v, default=None):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def to_design(x, project=None, client=None, kld=None, hours=None):
    """Design JSON from the costing tool's extraction result."""
    details = x.get("proposal_details") or {}
    feed = _num(details.get("raw_water_flow_per_train_m3_h")) or 0.0
    stage_perm = [_num(v, 0.0) for v in x.get("stage_permeate_flows") or []]
    stage_feed = [_num(v, 0.0) for v in x.get("stage_feed_flows") or []]
    stage_rej = [_num(v, 0.0) for v in x.get("stage_reject_flows") or []]
    perm = sum(stage_perm) if stage_perm else (feed * (_num(details.get("permeate_recovery_percent"), 75) / 100.0))
    hours = hours or (20 if perm <= 6 else 24)
    kld = kld or round(perm * hours)
    membranes = x.get("membrane_types") or []
    quantities = [int(_num(v, 0)) for v in x.get("membrane_quantities") or []]
    pvs = x.get("pv_values") or []
    pv_details = x.get("pressure_vessel_details") or []
    pump_details = x.get("pump_pressure_details") or []
    feed_type = "industrial" if any("PRO" in str(m).upper() for m in membranes) else "brackish"
    inputs = dict(kld=kld, hours=hours, feed=feed_type, tds=_num(details.get("tds_mg_l")) or 2000,
                  recovery=_num(details.get("permeate_recovery_percent")), project=project, client=client)
    d = rs.design({k: v for k, v in inputs.items() if v is not None})
    d["process"].update(permeate_m3h=round(perm, 2), feed_m3h=round(feed, 2) if feed else d["process"]["feed_m3h"],
                        reject_m3h=round(feed - perm, 2) if feed else d["process"]["reject_m3h"],
                        hpp_flow_m3h=_num(x.get("hp_pump_flow")) or d["process"]["hpp_flow_m3h"],
                        hpp_pressure_bar=_num(x.get("feed_pressure")) or d["process"]["hpp_pressure_bar"],
                        feed_tds_ppm=_num(details.get("tds_mg_l")) or d["process"]["feed_tds_ppm"],
                        costing_tool=dict(extraction_method=x.get("extraction_method"), ro_dosing_design=x.get("ro_dosing_design"),
                                          pressure_vessel_ranges=x.get("pressure_vessel_ranges"), pump_pressure_ranges=x.get("pump_pressure_ranges"),
                                          pt_io=x.get("pt_io"), pt_s1_io=x.get("pt_s1_io"), pt_s2_io=x.get("pt_s2_io"), pt_s3_io=x.get("pt_s3_io"),
                                          emfm_perm=[x.get("EMFM_PERM_S2"), x.get("EMFM_PERM_S3"), x.get("EMFM_PERM_S4")]))
    array = []
    size_in = 4 if any("4040" in str(m) for m in membranes) or perm <= 1.5 else 8
    mini_total = sum(quantities) if quantities else 0
    for i, m in enumerate(membranes):
        q = quantities[i] if i < len(quantities) else 6            # elements in the stage
        pv_raw = str(pvs[i]) if i < len(pvs) else ""
        import re
        mm = re.search(r"(\d+)\s*x\s*(\d+)", pv_raw)
        if mm:
            vessels, epv = int(mm.group(1)), int(mm.group(2))
        else:
            vessels = int(_num(pv_raw, 0)) or max(1, q // 6)       # costing tool gives the vessel count
            epv = max(1, round(q / vessels))
        if mini_total <= 8 and epv <= 3:                 # WTT Mini RO: single-element vessels in parallel
            vessels, epv = q, 1
        rng = next((_num(v.get("range")) for v in pv_details if int(_num(v.get("stage"), 0)) == i + 1), None)
        psi = int(rng) if rng in (300, 450, 600, 1000, 1200, 1500, 1800) else rs.STAGE_PSI[feed_type][min(i, 4)]
        part = (f"SE LIBRARIES\\RO PRESSURE VESSEL\\PROTEC\\{psi} PSI\\PROTEC_PV_{psi}PSI_STDPORT_6E.par" if epv == 6 else
                ("DHIVAKAR\\MINI RO-00\\RO-100-KLD\\3D DESIGN\\PV_300PSI_2D6D_1E.par" if (epv == 1 and size_in == 8) else
                 ("DHIVAKAR\\MINI RO-00\\RO-20-KLD\\RO_END_Port _01.par" if epv == 1 else f"PLACEHOLDER:{size_in}IN:{epv}E:{psi}PSI")))
        pump = next((p for p in pump_details if int(_num(p.get("stage"), 0)) == i + 1), None)
        array.append(dict(stage=i + 1, vessels=vessels, elems_per_vessel=epv, psi=psi, membrane=m,
                          feed_m3h=stage_feed[i] if i < len(stage_feed) else None, permeate_m3h=stage_perm[i] if i < len(stage_perm) else None,
                          concentrate_m3h=stage_rej[i] if i < len(stage_rej) else None, flux_lmh=None,
                          feed_pressure_bar=_num((pump or {}).get("odd_pressure")) or _num(x.get("feed_pressure")),
                          port="side port", port_dn="DN40" if size_in == 8 else "DN25",
                          booster_pump=bool(pump and i > 0 and _num(pump.get("range"), 0) > 0), vessel_part=part))
    if array:
        d["array"] = array
        d["membranes"] = dict(model=membranes[0], size_in=size_in, elements=sum(quantities), area_m2=rs.MEMBRANES[size_in]["area_m2"],
                              vessels=sum(a["vessels"] for a in array))
    d["source"] = dict(costing_tool=True, base=BASE)
    d["_stage_feed_flows"] = stage_feed
    d["title"] = f"{d['project']} RO {int(round(kld))} KLD" + (f" - {client}" if client else "")
    return d


def apply_items(design, items_json):
    """Overlay the costing tool's RO Standard item list (the equipment the user accepted) on a design.

    items_json: {"items": [{"description","type","model","w_qty","sb_qty","stage","range","flow"}, ...]}
    Vessels per stage and their PSI, membranes, feed pump, HPP and boosters (working + standby) are taken
    from the list; Protec library parts exist for 300/450/600/1000/1200/1500 PSI, so 150 PSI is built as 300.
    """
    items = items_json.get("items", [])
    vessels = [it for it in items if str(it.get("type", "")).upper().strip() == "PRESSURE VESSEL"]
    piping_sets = [it for it in items if "PIPING SET" in str(it.get("type", "")).upper()]
    if piping_sets:
        design["stage_piping"] = [dict(stage=it.get("stage"), in_dn=it.get("in_dn"), out_dn=it.get("out_dn"), model=it.get("model")) for it in piping_sets]
        lines = design.setdefault("lines", {})
        for it in piping_sets:
            if it.get("stage") and it.get("in_dn"):
                key = f"stage{it['stage']}_feed" if it["stage"] > 1 else "hpp_delivery_stage1_feed"
                lines[key] = dict(lines.get(key, {}), dn=it["in_dn"], material="SS316L", schedule=lines.get(key, {}).get("schedule", "SCH-10"),
                                  flow=lines.get(key, {}).get("flow"), source="costing tool piping set")
                if it.get("out_dn"):
                    lines[f"stage{it['stage']}_concentrate"] = dict(dn=it["out_dn"], material="SS316L", schedule="SCH-10", flow=None, source="costing tool piping set")
    membranes = [it for it in items if "MEMBRANE" in str(it.get("type", "")).upper() and int(it.get("w_qty") or 0) > 0]
    if vessels:
        array = []
        for i, it in enumerate(sorted(vessels, key=lambda v: v.get("stage") or v.get("no") or 0)):
            import re as _re
            nums = [int(n) for n in _re.findall(r"\d+", str(it.get("model") or "")) if int(n) in (150, 300, 450, 600, 1000, 1200, 1500, 1800)]
            psi_raw = nums[0] if nums else 300
            psi = psi_raw if psi_raw in (300, 450, 600, 1000, 1200, 1500) else (300 if psi_raw < 300 else 1500)
            n = int(it.get("w_qty") or 0)
            mem = membranes[i]["model"] if i < len(membranes) else (membranes[-1]["model"] if membranes else "")
            q = int(membranes[i]["w_qty"]) if i < len(membranes) else n * 6
            epv = max(1, round(q / n)) if n else 6
            old = design["array"][i] if i < len(design["array"]) else {}
            array.append(dict(old, stage=i + 1, vessels=n, elems_per_vessel=epv, psi=psi, psi_costing=psi_raw, membrane=mem,
                              vessel_part=(f"SE LIBRARIES\\RO PRESSURE VESSEL\\PROTEC\\{psi} PSI\\PROTEC_PV_{psi}PSI_STDPORT_6E.par" if epv == 6
                                           else f"PLACEHOLDER:8IN:{epv}E:{psi}PSI"),
                              costing_range_bar=it.get("range")))
        design["array"] = array
        design["membranes"] = dict(design.get("membranes", {}), model="/".join(sorted({m["model"] for m in membranes})) or design.get("membranes", {}).get("model"),
                                   elements=sum(int(m["w_qty"]) for m in membranes), vessels=sum(a["vessels"] for a in array))
    pumps = design.setdefault("pumps", {})
    for it in items:
        desc = str(it.get("description", "")).upper()
        rec = dict(model=it.get("model"), flow_m3h=it.get("flow"), head_bar=it.get("range"), working=int(it.get("w_qty") or 0),
                   standby=int(it.get("sb_qty") or 0), family=" ".join(str(it.get("model", "")).split()[:2]))
        if desc.startswith("FEED PUMP"):
            pumps["feed_pump"] = dict(pumps.get("feed_pump", {}), **rec)
        elif desc.startswith("HIGH PRESSURE PUMP"):
            pumps["hpp"] = dict(pumps.get("hpp", {}), **rec)
        elif desc.startswith("BOOSTER PUMP"):
            boosters = pumps.setdefault("boosters", [])
            st = it.get("stage") or (len(boosters) + 2)
            boosters[:] = [b for b in boosters if b.get("stage") != st] + [dict(stage=st, **rec)]
    pumps["boosters"] = sorted(pumps.get("boosters", []), key=lambda b: b["stage"])
    # stage flows from the tool's PDF data when the list added stages the sheet-based array did not have
    ct = (design.get("process") or {}).get("costing_tool") or {}
    for i, st in enumerate(design.get("array", [])):
        if not st.get("feed_m3h"):
            flows = design.get("_stage_feed_flows") or []
            if i < len(flows):
                st["feed_m3h"] = flows[i]
    # instruments, dosing, valves and the rest of the list are kept for the report / MR
    keep = ("TRANSMITTER", "FLOWMETER", "FLOW METER", "GAUGE", "LEVEL", "DOSING", "SENSOR", "ROTAMETER", "VALVE", "FILTER", "SWITCH", "ANALYSER", "ANALYZER")
    design["instruments_list"] = [dict(description=it.get("description"), type=it.get("type"), model=it.get("model"),
                                       qty=float(it.get("w_qty") or 0) + float(it.get("sb_qty") or 0))
                                  for it in items if any(k in (str(it.get("type", "")) + " " + str(it.get("description", ""))).upper() for k in keep)
                                  and "PRESSURE VESSEL" not in str(it.get("type", "")).upper()]
    design["costing_items"] = dict(source=items_json.get("source"), count=len(items))
    return design


def ro_state_from_proposal(full, slot="RO"):
    """The saved RO Standard state (lineItems + pdfData) of a proposal, for the requested slot."""
    draft = full.get("draft") or {}
    slots = draft.get("fixedROSlots") or {}
    cands = [slot] + [k for k in slots if k != slot]
    for k in cands:
        v = slots.get(k)
        if isinstance(v, dict) and isinstance(v.get("savedState"), dict) and v["savedState"].get("lineItems"):
            return k, v["savedState"]
    ex = draft.get("existingRO")
    if isinstance(ex, dict) and ex.get("lineItems"):
        return "existingRO", ex
    raise SystemExit("this proposal has no saved RO Standard items")


def items_from_state(state, source=""):
    """Costing tool lineItems -> the items JSON used by apply_items (stage inferred by order)."""
    items = []
    all_rows = []          # every saved row, zero quantities included (the web app shows the complete list)
    v_stage = 0
    b_stage = 1
    for li in state.get("lineItems", []):
        desc = str(li.get("desc") or li.get("description") or "").strip()
        renamed = str(li.get("renamed") or "").strip().upper()
        w = float(li.get("wQty") or li.get("w_qty") or 0)
        sb = float(li.get("sbQty") or li.get("sb_qty") or 0)
        model = li.get("modelNo") or li.get("model_no") or ""
        rec = dict(no=li.get("index"), description=desc, type=renamed or desc, model=str(model), w_qty=w, sb_qty=sb,
                   range=li.get("range"), flow=li.get("flow"), unit_price_inr=li.get("unitPrice"), total_price_inr=li.get("totalPrice"))
        if renamed == "PRESSURE VESSEL" and w > 0:
            v_stage += 1
            rec["stage"] = v_stage
        elif "PIPING SET" in renamed:
            import re as _re
            m = _re.search(r"stage\s*(\d+)", desc, _re.IGNORECASE)
            dns = _re.findall(r"DN\s*(\d+)", str(model))
            rec.update(stage=int(m.group(1)) if m else None, in_dn=f"DN{dns[0]}" if dns else None, out_dn=f"DN{dns[1]}" if len(dns) > 1 else None)
        elif desc.upper().startswith("BOOSTER PUMP") and w > 0:
            b_stage += 1
            rec["stage"] = b_stage
        rec["ssb_qty"] = float(li.get("ssbQty") or li.get("ssb_qty") or 0)
        rec["renamed"] = renamed
        all_rows.append(rec)
        if w > 0 or sb > 0:
            items.append(rec)
    return dict(source=source, items=items, all_rows=all_rows, attachment=state.get("attachmentName"), ro_type=state.get("roType"),
                region=state.get("region"), saved_at=state.get("savedAt"))


def from_proposal(pid, slot="RO", project=None, client=None, hours=None):
    import manual_project
    if manual_project.is_manual(pid):       # RO / RRO / NF of a manual project: sized from its capacity
        return manual_project.ro_design(pid, slot, project, client, hours)
    full = proposal(pid)
    used, state = ro_state_from_proposal(full, slot)
    items = items_from_state(state, source=f"{BASE}/api/proposal/{pid} slot {used}")
    pdf = state.get("pdfData") or {}
    project = project or (full.get("project") if str(full.get("project", "")).upper().startswith("WTT") else None) \
        or (pdf.get("proposal_details") or {}).get("project")
    client = client or full.get("customer")
    d = to_design(pdf, project=project, client=client, hours=hours) if pdf.get("membrane_types") else rs.design(dict(kld=float(full.get("draft", {}).get("fields", {}).get("flow") or 100), project=project, client=client))
    d = apply_items(d, items)
    d["source"] = dict(costing_tool=True, proposal=pid, slot=used, attachment=state.get("attachmentName"))
    return d, items


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("apply-items", help="overlay a costing-tool item list JSON onto a design JSON")
    p.add_argument("design_json"); p.add_argument("items_json"); p.add_argument("--out", required=True)
    p = sub.add_parser("from-proposal", help="design JSON straight from a saved proposal's RO Standard items")
    p.add_argument("proposal_id"); p.add_argument("--slot", default="RO"); p.add_argument("--out", required=True)
    p.add_argument("--project"); p.add_argument("--client"); p.add_argument("--hours", type=float); p.add_argument("--items-out")
    p = sub.add_parser("login"); p.add_argument("--user"); p.add_argument("--password")      # default: .env ERP_USER / ERP_PASSWORD
    p = sub.add_parser("extract"); p.add_argument("pdf"); p.add_argument("--out")
    sub.add_parser("proposals")
    p = sub.add_parser("proposal"); p.add_argument("id"); p.add_argument("--out")
    p = sub.add_parser("pdf", help="the tool's proposal PDF (Download PDF of a saved New Proposal)"); p.add_argument("id"); p.add_argument("--out-dir", required=True)
    p = sub.add_parser("design"); p.add_argument("extract_json"); p.add_argument("--out"); p.add_argument("--project"); p.add_argument("--client"); p.add_argument("--kld", type=float); p.add_argument("--hours", type=float)
    a = ap.parse_args()
    if a.cmd == "from-proposal":
        d, items = from_proposal(a.proposal_id, a.slot, a.project, a.client, a.hours)
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=2)
        if a.items_out:
            with open(a.items_out, "w", encoding="utf-8") as f:
                json.dump(items, f, indent=2)
        print(f"design written: {a.out}  ({len(items['items'])} costing items, attachment {items.get('attachment')})")
        print(rs.summary(d))
        return
    if a.cmd == "apply-items":
        with open(a.design_json, encoding="utf-8") as f:
            d = json.load(f)
        with open(a.items_json, encoding="utf-8") as f:
            items = json.load(f)
        d = apply_items(d, items)
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=2)
        print(f"design written: {a.out}")
        print(rs.summary(d))
        return
    if a.cmd == "login":
        print(json.dumps(login(a.user, a.password))[:500])
    elif a.cmd == "extract":
        data = extract(a.pdf)
        if a.out:
            with open(a.out, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        print(json.dumps({k: data[k] for k in ("membrane_types", "membrane_quantities", "pv_values", "hp_pump_flow", "feed_pressure",
                                                "pressure_vessel_ranges", "pump_pressure_ranges", "stage_feed_flows", "stage_permeate_flows") if k in data}, indent=1))
    elif a.cmd == "proposals":
        print(json.dumps(proposals(), indent=1)[:4000])
    elif a.cmd == "proposal":
        j = proposal(a.id)
        if a.out:
            with open(a.out, "w", encoding="utf-8") as f:
                json.dump(j, f, indent=2)
        print(json.dumps(j, indent=1)[:4000])
    elif a.cmd == "pdf":
        print("saved", proposal_pdf(a.id, a.out_dir))
    elif a.cmd == "design":
        with open(a.extract_json, encoding="utf-8") as f:
            x = json.load(f)
        d = to_design(x, project=a.project, client=a.client, kld=a.kld, hours=a.hours)
        if a.out:
            with open(a.out, "w", encoding="utf-8") as f:
                json.dump(d, f, indent=2)
            print(f"design written: {a.out}")
        print(rs.summary(d))


if __name__ == "__main__":
    main()
