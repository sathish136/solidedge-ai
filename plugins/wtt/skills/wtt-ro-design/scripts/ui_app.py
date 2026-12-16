"""WTT RO 3D Designer UI: upload the projection sheet, review the equipment / instrument
list, press "Create 3D in ST8" and the skid is built live in the open Solid Edge.

    python -I ui_app.py              # http://localhost:8765

Flow
1. Upload the IMSDesign PDF (or type a saved costing-tool proposal number).  The sheet goes
   through WTT's costing tool extraction when logged in (costing_tool.py login ...), otherwise
   through the local reader; the costing tool's saved item list is used when a proposal number
   is given.
2. The equipment table (vessels per stage, membranes, pumps, instruments, dosing, valves) is
   shown with editable quantities and include/exclude ticks.
3. "Create 3D in ST8" runs se_build in a background thread against the user's Solid Edge
   session and streams the progress; the assembly, STEP, drawing and MR land under AI-DESIGNS.
"""
import json
import os
import re
import subprocess
import sys
import threading
import time
import traceback
import uuid

from flask import Flask, jsonify, redirect, render_template_string, request, send_file, session

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ro_sizing as rs  # noqa: E402
import costing_tool as ct  # noqa: E402
import ro_items  # noqa: E402

OUT_ROOT = os.environ.get("WTT_OUT_ROOT", r"C:\Users\Administrator\Desktop\ST8 3d\AI-DESIGNS\UI")
WORK = os.path.join(OUT_ROOT, "work")
os.makedirs(WORK, exist_ok=True)
DIST = os.path.join(os.path.dirname(HERE), "ui", "dist")      # React build (npm run build in ../ui)

app = Flask(__name__, static_folder=os.path.join(DIST, "assets") if os.path.isdir(DIST) else None, static_url_path="/assets")
JOBS = {}


# ---------------------------------------------------------------- login (company ERP accounts)
def _secret_key():
    p = os.path.join(WORK, ".session_key")
    try:
        with open(p, "rb") as f:
            return f.read()
    except Exception:
        k = os.urandom(32)
        with open(p, "wb") as f:
            f.write(k)
        return k


app.secret_key = _secret_key()
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", PERMANENT_SESSION_LIFETIME=12 * 3600)
OPEN_PATHS = ("/api/auth/", "/assets/", "/app", "/favicon", "/tracker", "/api/tracker")   # tracker: the team marks it without an ERP login


@app.before_request
def _require_login():
    p = request.path
    if p == "/" or any(p.startswith(x) for x in OPEN_PATHS):
        return None
    if p.startswith("/api/") and not session.get("user"):
        return jsonify(error="login required"), 401
    return None


@app.route("/api/auth/login", methods=["POST"])
def api_auth_login():
    b = request.get_json(force=True)
    user, pw = (b.get("user") or "").strip(), b.get("password") or ""
    try:
        info = ct.verify_user(user, pw)
    except Exception as ex:
        return jsonify(error=str(ex)[:160]), 401
    session.permanent = True
    session["user"] = user
    session["name"] = info.get("full_name") or info.get("name") or user
    return jsonify(user=user, name=session["name"])


@app.route("/api/auth/me")
def api_auth_me():
    if not session.get("user"):
        return jsonify(user=None)
    return jsonify(user=session["user"], name=session.get("name"))


@app.route("/api/auth/logout", methods=["POST"])
def api_auth_logout():
    session.clear()
    return jsonify(ok=True)


# ---------------------------------------------------------------- Design Studio support tracker (MD: 3 weeks, every team daily)
# One page, hosted here (user 2026-11-03: "create host here, no artifact"): assets/support_tracker.html; the marks
# (Present / Absent / Holiday + note per session per day, progress % per team) live in one JSON file in WORK.
TRACKER_FILE = os.path.join(WORK, "support_tracker.json")
TRACKER_LOCK = threading.Lock()
TRACKER_TEAMS = ("civil", "pid", "mech", "hf", "elec", "anim")


def _tracker_load():
    try:
        with open(TRACKER_FILE, encoding="utf-8") as fh:
            d = json.load(fh)
    except Exception:
        d = {}
    d.setdefault("cells", {})
    d.setdefault("teams", {})
    d.setdefault("holidays", {})                                      # whole-day holidays: day id -> {name, at, by}
    return d


def _tracker_save(d):
    tmp = TRACKER_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(d, fh, indent=1)
    os.replace(tmp, TRACKER_FILE)


def _tracker_out(d):
    return jsonify(cells=d["cells"], teams=d["teams"], holidays=d["holidays"], file=TRACKER_FILE)


@app.route("/tracker")
def tracker_page():
    with open(os.path.join(os.path.dirname(HERE), "assets", "support_tracker.html"), encoding="utf-8") as fh:
        resp = app.response_class(fh.read(), mimetype="text/html")
    resp.headers["Cache-Control"] = "no-store, must-revalidate"
    return resp


@app.route("/api/tracker")
def api_tracker():
    with TRACKER_LOCK:
        return _tracker_out(_tracker_load())


@app.route("/api/tracker/cell", methods=["POST"])
def api_tracker_cell():
    b = request.get_json(force=True) or {}
    k = str(b.get("k") or "")
    if not re.fullmatch(r"w[1-3]d[1-6]_(" + "|".join(TRACKER_TEAMS) + ")", k):
        return jsonify(error="bad cell id"), 400
    s = str(b.get("s") or "").upper()[:1]
    if s not in ("", "P", "A", "H"):
        return jsonify(error="status must be P, A, H or empty"), 400
    note = str(b.get("note") or "").strip()[:500]
    who = str(b.get("who") or "").strip()[:300]                       # who attended (names)
    times = []
    for key in ("t_from", "t_to"):                                    # actual timing of the session, HH:MM
        v = str(b.get(key) or "").strip()
        times.append(v if re.fullmatch(r"\d{2}:\d{2}", v) else "")
    with TRACKER_LOCK:
        d = _tracker_load()
        if not s and not note and not who:
            d["cells"].pop(k, None)
        else:
            d["cells"][k] = dict(s=s, note=note, who=who, t_from=times[0], t_to=times[1],
                                 at=time.strftime("%Y-%m-%d %H:%M"), by=session.get("name") or "")
        _tracker_save(d)
        return _tracker_out(d)


@app.route("/api/tracker/holiday", methods=["POST"])
def api_tracker_holiday():
    """Mark (or clear) a whole day as a holiday for every team (user 2026-11-13: "add holiday also")."""
    b = request.get_json(force=True) or {}
    day = str(b.get("day") or "")
    if not re.fullmatch(r"w[1-3]d[1-6]", day):
        return jsonify(error="bad day id"), 400
    name = str(b.get("name") or "").strip()[:80]
    with TRACKER_LOCK:
        d = _tracker_load()
        if b.get("on"):
            d["holidays"][day] = dict(name=name or "Holiday", at=time.strftime("%Y-%m-%d %H:%M"), by=session.get("name") or "")
        else:
            d["holidays"].pop(day, None)
        _tracker_save(d)
        return _tracker_out(d)


@app.route("/api/tracker/team", methods=["POST"])
def api_tracker_team():
    b = request.get_json(force=True) or {}
    team = str(b.get("team") or "")
    if team not in TRACKER_TEAMS:
        return jsonify(error="unknown team"), 400
    try:
        pr = max(0, min(100, int(round(float(b.get("progress") or 0)))))
    except (TypeError, ValueError):
        return jsonify(error="progress must be a number"), 400
    with TRACKER_LOCK:
        d = _tracker_load()
        d["teams"][team] = dict(progress=pr, at=time.strftime("%Y-%m-%d %H:%M"), by=session.get("name") or "")
        _tracker_save(d)
        return _tracker_out(d)


@app.route("/app")
@app.route("/app/<path:_p>")
def react_app(_p=None):
    index = os.path.join(DIST, "index.html")
    if os.path.exists(index):
        with open(index, encoding="utf-8") as fh:
            resp = app.response_class(fh.read(), mimetype="text/html")
        resp.headers["Cache-Control"] = "no-store, must-revalidate"   # new builds show without Ctrl+F5
        return resp
    return "React build not found: run `npm run build` in the ui folder", 404


def solid_edge_running():
    try:
        import subprocess
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Edge.exe", "/NH"], capture_output=True, text=True, timeout=10).stdout
        return "Edge.exe" in out
    except Exception:
        return False


@app.route("/api/session")
def api_session():
    """Costing tool session (auto-login with the .env credentials) and Solid Edge status."""
    out = dict(base=ct.BASE, user=ct.ENV.get("ERP_USER"), solid_edge=solid_edge_running(), ok=False)
    try:
        ct.ensure_login()
        out["ok"] = True
        out["full_name"] = ct._USER.get("full_name")
    except Exception as ex:
        out["error"] = str(ex)[:160]
    return jsonify(out)


@app.route("/api/proposals")
def api_proposals():
    """Saved proposals, newest first, for the dropdown (id, customer, project, date)."""
    try:
        rows = ct.proposals()
        if isinstance(rows, dict):
            rows = rows.get("proposals") or rows.get("data") or []
        out = []
        for x in rows:
            pid = x.get("proposal_id") or x.get("id") or x.get("proposal_no")
            if not pid:
                continue
            proj = x.get("project")
            out.append(dict(id=pid, project=proj if proj and proj not in ("—", "-") else "", customer=x.get("customer") or "",
                            date=(x.get("created_at") or x.get("date") or "")[:10], capacity=x.get("capacity") or x.get("flow")))
        out.sort(key=lambda r: r["date"], reverse=True)
        return jsonify(ok=True, proposals=out[:300])
    except Exception as ex:
        return jsonify(ok=False, error=str(ex)[:200])


@app.route("/api/items", methods=["POST"])
def api_items():
    """Complete RO Standard item tree + hydraulic reference tables for a design (no prices)."""
    body = request.get_json(force=True)
    d = body.get("design") or {}
    return jsonify(ok=True, **ro_items.build_items(d))

PAGE = r"""
<!doctype html><html><head><meta charset="utf-8"><title>WTT RO 3D Designer</title>
<style>
:root{--navy:#0b2945;--blue:#1769d2;--ink:#172234;--muted:#6f7b8c;--line:#dce4ed;--soft:#f5f8fb;--ok:#146346;--warn:#805a05;--bad:#a92b23}
*{box-sizing:border-box}body{margin:0;font-family:Inter,"Segoe UI",Arial,sans-serif;color:var(--ink);background:#edf2f7}
header{background:var(--navy);color:#fff;padding:12px 22px;display:flex;justify-content:space-between;align-items:center}
header b{font-size:17px}main{max-width:1250px;margin:14px auto;padding:0 12px}
.card{background:#fff;border:1px solid var(--line);border-radius:12px;padding:16px;margin-bottom:14px;box-shadow:0 8px 24px rgba(17,42,70,.06)}
h3{margin:0 0 10px;font-size:15px;color:var(--navy)}label{font-size:12px;color:var(--muted);display:block;margin-bottom:3px}
input,select{font:inherit;padding:7px 9px;border:1px solid var(--line);border-radius:8px;width:100%}
.row{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px}
button{font:inherit;padding:9px 16px;border-radius:9px;border:0;background:var(--blue);color:#fff;cursor:pointer;font-weight:600}
button.secondary{background:#e6edf5;color:var(--navy)}button:disabled{opacity:.5;cursor:default}
table{width:100%;border-collapse:collapse;font-size:13px}th{background:var(--navy);color:#fff;text-align:left;padding:7px 8px;font-weight:600}
td{padding:6px 8px;border-bottom:1px solid var(--line)}td input{padding:4px 6px}tr.off td{color:#aab;text-decoration:line-through}
.kpi{display:flex;gap:10px;flex-wrap:wrap}.kpi div{background:var(--soft);border:1px solid var(--line);border-radius:10px;padding:8px 12px;min-width:150px}
.kpi small{display:block;color:var(--muted);font-size:11px}.kpi b{font-size:15px}
#log{background:#0b2945;color:#cfe3ff;font-family:Consolas,monospace;font-size:12px;padding:10px;border-radius:8px;max-height:260px;overflow:auto;white-space:pre-wrap}
.pill{display:inline-block;padding:2px 8px;border-radius:999px;font-size:11px;background:#eef6ff;color:#195aa3;margin-left:6px}
.ok{color:var(--ok)}.bad{color:var(--bad)}
</style></head><body>
<header><b>WTT INTERNATIONAL — RO 3D Designer (Solid Edge 2026)</b><span id="who"></span></header>
<main>
<div class="card"><h3>1. Projection sheet</h3>
<div class="row">
 <div><label>IMSDesign projection PDF</label><input type="file" id="pdf" accept="application/pdf"></div>
 <div><label>or saved costing-tool proposal no.</label><input id="prop" placeholder="PROP-26-10-00nn"></div>
 <div><label>Project</label><input id="project" placeholder="WTT-0781"></div>
 <div><label>Client</label><input id="client" placeholder="GM GREENTECH"></div>
 <div><label>Hours / day</label><input id="hours" value="20"></div>
 <div><label>Layout</label><select id="layout"><option value="compact">Compact (agent's choice)</option><option value="reference">WTT reference arrangement</option></select></div>
</div>
<div style="margin-top:10px;display:flex;gap:8px"><button id="btnExtract">Read sheet / load proposal</button>
<span id="extractStatus" class="pill" style="display:none"></span></div></div>

<div class="card" id="basis" style="display:none"><h3>2. Design basis</h3><div class="kpi" id="kpis"></div></div>

<div class="card" id="equip" style="display:none"><h3>3. Equipment & instruments (tick what is needed, edit quantities)</h3>
<table><thead><tr><th>#</th><th>Use</th><th>Item</th><th>Type</th><th>Model / size</th><th>Stage</th><th>Qty</th><th>Standby</th></tr></thead><tbody id="items"></tbody></table>
<div style="margin-top:10px;display:flex;gap:8px"><button class="secondary" id="btnAdd">+ add instrument</button></div></div>

<div class="card" id="buildCard" style="display:none"><h3>4. Create 3D</h3>
<div class="row"><div><label>Output folder</label><input id="out" value="{{out_root}}"></div>
<div><label>Drawing</label><select id="draft"><option value="1">GA drawing + PDF</option><option value="0">Assembly only</option></select></div></div>
<div style="margin-top:10px;display:flex;gap:8px;align-items:center"><button id="btnBuild">Create 3D in ST8</button><span id="buildStatus"></span></div>
<div id="log" style="margin-top:10px;display:none"></div>
<div id="result" style="margin-top:10px"></div></div>
</main>
<script>
let DESIGN=null;
const $=id=>document.getElementById(id);
function kpi(label,val){return `<div><small>${label}</small><b>${val??'-'}</b></div>`}
function renderBasis(d){const p=d.process||{};$('kpis').innerHTML=
 kpi('Title',d.title)+kpi('Permeate m3/h',p.permeate_m3h)+kpi('Feed m3/h',p.feed_m3h)+kpi('Recovery %',p.recovery_pct)+
 kpi('HPP m3/h @ bar',`${p.hpp_flow_m3h} @ ${p.hpp_pressure_bar}`)+kpi('Membranes',`${(d.membranes||{}).elements} x ${(d.membranes||{}).model}`)+
 kpi('Vessels',(d.array||[]).map(s=>s.vessels+'x'+s.elems_per_vessel+'E/'+s.psi+'PSI').join(' | '))+kpi('Skid (mm)',`${d.skid.length_mm} x ${d.skid.width_mm} x ${d.skid.height_mm}`);
 $('basis').style.display='block'}
function rowsFromDesign(d){const rows=[];let n=1;
 (d.array||[]).forEach(s=>rows.push({use:1,item:`PRESSURE VESSEL stage ${s.stage}`,type:'PRESSURE VESSEL',model:`${s.psi} PSI ${s.elems_per_vessel}E`,stage:s.stage,qty:s.vessels,sb:0,key:'vessel'}));
 const m=d.membranes||{};rows.push({use:1,item:'RO MEMBRANE',type:'RO MEMBRANE',model:m.model,stage:'',qty:m.elements,sb:0,key:'membrane'});
 const pu=d.pumps||{};if(pu.feed_pump&&(pu.feed_pump.model||pu.feed_pump.family))rows.push({use:1,item:'FEED PUMP',type:'SURFACE MOUNTED PUMP',model:pu.feed_pump.model||pu.feed_pump.family,stage:'',qty:pu.feed_pump.working??1,sb:pu.feed_pump.standby??0,key:'feed_pump'});
 if(pu.hpp)rows.push({use:1,item:'HIGH PRESSURE PUMP',type:'HIGH PRESSURE PUMP',model:pu.hpp.model||pu.hpp.family,stage:1,qty:pu.hpp.working??1,sb:pu.hpp.standby??0,key:'hpp'});
 (pu.boosters||[]).forEach(b=>rows.push({use:1,item:`BOOSTER PUMP stage ${b.stage}`,type:'HIGH PRESSURE PUMP',model:b.model||b.family,stage:b.stage,qty:b.working??1,sb:b.standby??0,key:'booster'}));
 if(d.prefilter)rows.push({use:1,item:'CARTRIDGE FILTER',type:'PRE-FILTER',model:d.prefilter.type,stage:'',qty:1,sb:0,key:'prefilter'});
 if(d.cip)rows.push({use:1,item:'CIP TANK',type:'TANK',model:(d.cip.tank_liters||'')+' L',stage:'',qty:1,sb:0,key:'cip'});
 const inst=d.instruments_list&&d.instruments_list.length?d.instruments_list:defaultInstruments(d);
 inst.forEach(i=>rows.push({use:1,item:i.description,type:i.type||'',model:i.model||'',stage:i.stage||'',qty:i.qty??1,sb:0,key:'instrument'}));
 return rows}
function defaultInstruments(d){const n=(d.array||[]).length;const out=[{description:'PRESSURE TRANSMITTER - PRE-FILTER IN & OUT',type:'PRESSURE TRANSMITTER',qty:2},{description:'PRESSURE GAUGE - PRE-FILTER IN & OUT',type:'PRESSURE GAUGE',qty:2},{description:'ELECTROMAGNETIC FLOWMETER - FEED',type:'FLOWMETER',qty:1},{description:'pH SENSOR - FEED',type:'SENSOR',qty:1},{description:'CONDUCTIVITY SENSOR - PERMEATE',type:'SENSOR',qty:1}];
 for(let s=1;s<=n;s++){out.push({description:`PRESSURE TRANSMITTER - STAGE ${s} - IN & OUT`,type:'PRESSURE TRANSMITTER',qty:2,stage:s});out.push({description:`PRESSURE GAUGE - STAGE ${s} - IN & OUT`,type:'PRESSURE GAUGE',qty:2,stage:s});out.push({description:`FLOWMETER - PERMEATE - STAGE ${s}`,type:'FLOWMETER',qty:1,stage:s})}
 out.push({description:'FLOWMETER - REJECT',type:'FLOWMETER',qty:1});out.push({description:'RO DOSING PUMP - ANTISCALANT',type:'DOSING PUMP',qty:1});out.push({description:'RO DOSING PUMP - ACID',type:'DOSING PUMP',qty:1});return out}
function renderRows(rows){$('items').innerHTML=rows.map((r,i)=>`<tr data-i="${i}" class="${r.use?'':'off'}"><td>${i+1}</td><td><input type="checkbox" ${r.use?'checked':''} onchange="toggle(${i},this.checked)"></td>
 <td><input value="${r.item}" onchange="ROWS[${i}].item=this.value"></td><td>${r.type}</td><td><input value="${r.model||''}" onchange="ROWS[${i}].model=this.value"></td><td>${r.stage||''}</td>
 <td><input type="number" step="1" value="${r.qty}" onchange="ROWS[${i}].qty=+this.value" style="width:70px"></td><td><input type="number" step="1" value="${r.sb}" onchange="ROWS[${i}].sb=+this.value" style="width:70px"></td></tr>`).join('');
 $('equip').style.display='block';$('buildCard').style.display='block'}
let ROWS=[];function toggle(i,v){ROWS[i].use=v?1:0;renderRows(ROWS)}
$('btnAdd').onclick=()=>{ROWS.push({use:1,item:'NEW INSTRUMENT',type:'INSTRUMENT',model:'',stage:'',qty:1,sb:0,key:'instrument'});renderRows(ROWS)};
$('btnExtract').onclick=async()=>{const st=$('extractStatus');st.style.display='inline-block';st.textContent='reading...';$('btnExtract').disabled=true;
 const fd=new FormData();if($('pdf').files[0])fd.append('pdf',$('pdf').files[0]);fd.append('proposal',$('prop').value);fd.append('project',$('project').value);fd.append('client',$('client').value);fd.append('hours',$('hours').value);
 try{const r=await fetch('/api/extract',{method:'POST',body:fd});const j=await r.json();if(!j.ok){st.textContent='error: '+j.error;st.className='pill bad';return}
 DESIGN=j.design;st.textContent=j.note;st.className='pill ok';renderBasis(DESIGN);ROWS=rowsFromDesign(DESIGN);renderRows(ROWS)}catch(e){st.textContent='error '+e}finally{$('btnExtract').disabled=false}};
$('btnBuild').onclick=async()=>{if(!DESIGN)return;$('btnBuild').disabled=true;$('log').style.display='block';$('log').textContent='';$('result').innerHTML='';
 const body={design:DESIGN,rows:ROWS,out:$('out').value,draft:$('draft').value==='1',layout:$('layout').value};
 const r=await fetch('/api/build',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const j=await r.json();
 const poll=async()=>{const s=await (await fetch('/api/status/'+j.job)).json();$('log').textContent=s.log.join('\n');$('log').scrollTop=1e9;$('buildStatus').textContent=s.state;
  if(s.state==='done'){$('btnBuild').disabled=false;$('result').innerHTML=`<b class="ok">Built in Solid Edge.</b><br>Assembly: ${s.result.assembly}<br>${s.result.pdf?('Drawing: '+s.result.pdf+'<br>'):''}STEP: ${s.result.step||''}<br>Report: ${s.result.report}<br>MR: ${s.result.mr||''}`}
  else if(s.state==='failed'){$('btnBuild').disabled=false;$('result').innerHTML='<b class="bad">Failed: '+s.error+'</b>'}else setTimeout(poll,1500)};poll()};
</script></body></html>
"""


@app.route("/")
def index():
    if os.path.exists(os.path.join(DIST, "index.html")):
        return redirect("/app")                 # the React app; the legacy page stays at /classic
    return render_template_string(PAGE, out_root=OUT_ROOT)


@app.route("/classic")
def classic():
    return render_template_string(PAGE, out_root=OUT_ROOT)


EXTRACT_STEPS_PDF = [("upload", "Sheet received"), ("ocr", "Costing tool reads the IMSDesign sheet (OCR)"), ("basis", "Design basis, array and pumps"),
                     ("items", "RO Standard items with sub-items"), ("tables", "Hydraulic tables and RO frame")]
EXTRACT_STEPS_PROP = [("fetch", "Loading the saved proposal"), ("basis", "Design basis, array and pumps"),
                      ("items", "RO Standard items with sub-items"), ("tables", "Hydraulic tables and RO frame")]


def run_extract(job, path, prop, project, client, hours, slot="RO"):
    """Background reader: the costing tool's OCR takes 30-60 s, so the page polls /api/status/<job>
    and animates the steps."""
    J = JOBS[job]
    log = J["log"]

    def step(key, msg=None):
        J["step"] = key
        log.append(msg or dict(EXTRACT_STEPS_PDF + EXTRACT_STEPS_PROP)[key])

    try:
        if prop:
            step("fetch", f"loading manual project {prop} ({slot})" if prop.startswith("MAN-") else f"loading proposal {prop} from the costing tool")
            d, items = ct.from_proposal(prop, slot=slot, project=project, client=client, hours=hours)
            d["costing_rows"] = items.get("all_rows") or items.get("items") or []
            note = (f"manual project {prop} ({slot}): sized from the wizard, {len(d['costing_rows'])} items" if prop.startswith("MAN-")
                    else f"costing tool proposal {prop}: {len(d['costing_rows'])} saved items")
            step("basis")
        else:
            step("ocr", "costing tool is reading the sheet (OCR, 30-60 s) ...")
            x = None
            err = ""
            for attempt in (1, 2):                      # the tool's OCR sometimes times out when the server is busy
                try:
                    x = ct.extract(path)
                    break
                except (Exception, SystemExit) as ex:
                    err = str(ex)
                    if "timed out" not in err.lower() or attempt == 2:
                        break
                    log.append("OCR timed out on the server, trying once more ...")
            step("basis")
            if x is not None:
                d = ct.to_design(x, project=project, client=client, hours=hours)
                note = f"costing tool extraction ({x.get('extraction_method')})"
            else:
                import parse_projection as pp
                text = pp.pdf_text(path)
                if len(text.strip()) < 200:
                    raise RuntimeError(f"The costing tool could not read this sheet ({err[:120]}) and the PDF has no text layer for the local reader. Try again, or save it as a proposal in the costing tool and pick it from the list.")
                p = pp.parse(text)
                d = pp.to_design(p, project=project, client=client, hours=hours)
                note = f"local sheet reader (costing tool unavailable: {err[:60]})"
        if not d.get("layout"):
            d["layout"] = "compact"
        with open(os.path.join(WORK, "last_design.json"), "w", encoding="utf-8") as fh:
            json.dump(d, fh, indent=2)
        step("items")
        tree = ro_items.build_items(d)
        step("tables")
        J.update(state="done", result=dict(design=d, note=note, items=tree["items"], reference=tree["reference"]))
        log.append("done")
    except (Exception, SystemExit) as ex:          # SystemExit would otherwise kill the thread silently
        traceback.print_exc()
        msg = str(ex)
        if "401" in msg or "UNAUTHORIZED" in msg.upper() or "not logged in" in msg:
            msg = "Costing tool login failed: check ERP_USER / ERP_PASSWORD in the skill's .env file."
        J.update(state="failed", error=msg[:300])
        log.append("FAILED: " + msg[:300])


@app.route("/api/extract", methods=["POST"])
def api_extract():
    """Starts the reader job; returns {job, steps}. Poll /api/status/<job>."""
    project = request.form.get("project") or None
    client = request.form.get("client") or None
    hours = float(request.form.get("hours") or 20)
    prop = (request.form.get("proposal") or "").strip()
    path = None
    if not prop:
        f = request.files.get("pdf")
        if not f:
            return jsonify(ok=False, error="upload a projection PDF or pick a saved proposal")
        path = os.path.join(WORK, f"{uuid.uuid4().hex[:8]}_{f.filename}")
        f.save(path)
    job = uuid.uuid4().hex[:8]
    steps = EXTRACT_STEPS_PROP if prop else EXTRACT_STEPS_PDF
    JOBS[job] = dict(state="running", kind="extract", step=steps[0][0], log=[steps[0][1]], result=None, error=None, started=time.time())
    slot = (request.form.get("slot") or "RO").strip().upper()
    threading.Thread(target=run_extract, args=(job, path, prop, project, client, hours, slot), daemon=True).start()
    return jsonify(ok=True, job=job, steps=[dict(key=k, label=v) for k, v in steps])


@app.route("/api/ro/size", methods=["POST"])
def api_ro_size():
    """RO 3D manual wizard: WTT sizing for {kld, tds, recovery, feed, hours} -> stage table and pumps to start from"""
    import ro_sizing as rs
    b = request.get_json(force=True) or {}
    try:
        inp = dict(kld=float(b.get("kld") or 0), tds=float(b.get("tds") or 3000), feed=b.get("feed") or "brackish",
                   hours=float(b.get("hours") or 20), force_custom=True)
        if b.get("recovery"):
            inp["recovery"] = float(b["recovery"])
        d = rs.design(inp)
    except (Exception, SystemExit) as ex:
        return jsonify(ok=False, error=str(ex)[:200])
    p = d["pumps"]; pr = d["process"]
    arr = [dict(vessels=st["vessels"], elems=st["elems_per_vessel"], psi=st["psi"], membrane=st.get("membrane") or "",
                feed_m3h=st.get("feed_m3h"), permeate_m3h=st.get("permeate_m3h"), flux=st.get("flux_lmh"),
                booster=dict(on=bool(st.get("booster_pump")), model="", head_bar=3, working=1, standby=0)) for st in d["array"]]
    return jsonify(ok=True, array=arr, membrane=d["membranes"].get("model"),
                   hpp=dict(model=p["hpp"].get("model") or p["hpp"].get("family") or "", working=1, standby=1,
                            flow=p["hpp"].get("flow_m3h"), head=p["hpp"].get("head_bar"), kw=p["hpp"].get("motor_kw")),
                   feed_pump=dict(on=True, model=(p.get("feed_pump") or {}).get("model") or "", working=1, standby=1,
                                  flow=(p.get("feed_pump") or {}).get("flow_m3h"), head=(p.get("feed_pump") or {}).get("head_bar")),
                   process=dict(feed_m3h=pr.get("feed_m3h"), permeate_m3h=pr.get("permeate_m3h"), reject_m3h=pr.get("reject_m3h"),
                                recovery=pr.get("recovery_pct"), flux=pr.get("flux_lmh"), hpp_bar=pr.get("hpp_pressure_bar")),
                   skid=dict(l=d["skid"].get("length_mm"), w=d["skid"].get("width_mm"), h=d["skid"].get("height_mm")))


def apply_tree(design, items):
    """Write the React app's edited item tree (use ticks, quantities, models) back into the design."""
    flat = ro_items.flatten(items)
    vessels = [r for r in flat if r.get("key") == "vessel"]
    arr = design.get("array", [])
    kept = []
    for st, r in zip(arr, vessels):
        if r.get("use", True):
            st["vessels"] = int(float(r.get("w_qty") or st["vessels"]))
            kept.append(st)
    if kept:
        design["array"] = kept
    pumps = design.setdefault("pumps", {})
    for r in flat:
        k = r.get("key")
        if k == "hpp" and r.get("use", True):
            pumps["hpp"] = dict(pumps.get("hpp", {}), model=r.get("model") or pumps.get("hpp", {}).get("model"), working=int(float(r.get("w_qty") or 1)), standby=int(float(r.get("sb_qty") or 0)))
        elif k == "feed_pump":
            if r.get("use", True):
                pumps["feed_pump"] = dict(pumps.get("feed_pump", {}), model=r.get("model"), working=int(float(r.get("w_qty") or 1)), standby=int(float(r.get("sb_qty") or 0)))
            else:
                pumps.pop("feed_pump", None)
    bo = [r for r in flat if r.get("key") == "booster"]
    for b, r in zip(pumps.get("boosters", []), bo):
        b.update(model=r.get("model") or b.get("model"), working=int(float(r.get("w_qty") or 1)), standby=int(float(r.get("sb_qty") or 0)), use=bool(r.get("use", True)))
    pumps["boosters"] = [b for b in pumps.get("boosters", []) if b.get("use", True)]
    design["instruments_list"] = [dict(description=r.get("description"), type=r.get("renamed"), model=r.get("model"), qty=float(r.get("w_qty") or 0) + float(r.get("sb_qty") or 0))
                                  for r in flat if r.get("key") in ("instrument", "dosing", "valve", "tank") and r.get("use", True)]
    design["item_tree"] = items
    return design


def apply_rows(design, rows):
    """Write the user's ticks and quantities back into the design."""
    vessels = [r for r in rows if r.get("key") == "vessel" and r.get("use")]
    for st, r in zip(design.get("array", []), vessels):
        st["vessels"] = int(r.get("qty") or st["vessels"])
    design["array"] = [st for st, r in zip(design.get("array", []), [r for r in rows if r.get("key") == "vessel"]) if r.get("use")] or design["array"]
    pumps = design.setdefault("pumps", {})
    for r in rows:
        k = r.get("key")
        if k == "hpp" and r.get("use"):
            pumps["hpp"] = dict(pumps.get("hpp", {}), model=r.get("model") or pumps.get("hpp", {}).get("model"), working=int(r.get("qty") or 1), standby=int(r.get("sb") or 0))
        elif k == "feed_pump":
            if r.get("use"):
                pumps["feed_pump"] = dict(pumps.get("feed_pump", {}), model=r.get("model"), working=int(r.get("qty") or 1), standby=int(r.get("sb") or 0))
            else:
                pumps.pop("feed_pump", None)
        elif k == "booster":
            for b in pumps.get("boosters", []):
                if str(b.get("stage")) == str(r.get("stage")):
                    b.update(model=r.get("model") or b.get("model"), working=int(r.get("qty") or 1), standby=int(r.get("sb") or 0), use=bool(r.get("use")))
            pumps["boosters"] = [b for b in pumps.get("boosters", []) if b.get("use", True)]
    design["instruments_list"] = [dict(description=r.get("item"), type=r.get("type"), model=r.get("model"), qty=float(r.get("qty") or 0), stage=r.get("stage"))
                                  for r in rows if r.get("key") == "instrument" and r.get("use")]
    design["ui_rows"] = rows
    return design


def run_build(job, design, out_root, draft, layout):
    log = JOBS[job]["log"]
    try:
        import pythoncom
        pythoncom.CoInitialize()
        import se_common as se
        import se_build
        design["layout"] = layout
        log.append("connecting to Solid Edge ...")
        se._app = None                      # never reuse a proxy made by an earlier job's thread
        se.connect(visible=True)
        log.append("attached" if se._attached else "started a new visible Solid Edge")
        b = se_build.Builder(design, out_root, copy_parts=True)
        orig_log = b.placed

        class Tracker(list):
            def append(self, item):
                super().append(item)
                if len(self) % 10 == 0:
                    log.append(f"placed {len(self)} parts ... ({item.get('tag')})")
        b.placed = Tracker()
        out = b.build(draft=draft, step=True, live=True)
        log.append(f"assembly saved: {out['assembly']}")
        try:
            import make_mr
            mr_path = os.path.join(os.path.dirname(b.dir), "MR", f"{b.project}-RO-MR.xlsx")
            os.makedirs(os.path.dirname(mr_path), exist_ok=True)
            import subprocess
            dj = os.path.join(b.dir, "design.json")
            with open(dj, "w", encoding="utf-8") as fh:
                json.dump(design, fh, indent=2)
            subprocess.run([sys.executable, "-I", os.path.join(HERE, "make_mr.py"), dj, "--out", mr_path, "--bom", os.path.join(b.dir, "bom.json")], check=False, capture_output=True)
            out["mr"] = mr_path
        except Exception as ex:
            log.append(f"MR skipped: {ex}")
        out["report"] = os.path.join(b.dir, "build_report.md")
        if out.get("coverage"):
            s = out["coverage"]["summary"]
            log.append(f"instrument check: {s['ok']} of {s['rows']} list instruments found in 3D, {s['partial']} partial, "
                       f"{s['missing']} missing, {s['not_modelled']} not modelled, {s['extras']} extra in 3D")
        if out.get("bom_pages"):
            log.append(f"GA drawing: sheet 1 views, sheet 2 BOM ({out['bom_pages']} column page(s)"
                       + (f", {out['bom_extra_sheets']} continuation sheet(s)" if out.get("bom_extra_sheets") else "") + ")")
        try:
            se.show_assembly(out["assembly"], b.dir)        # only the finished assembly stays on screen
            log.append("assembly opened in Solid Edge")
        except Exception as ex:
            log.append(f"could not bring the assembly to the front: {str(ex)[:80]}")
        if out.get("todo"):
            log.append("still for the designer: " + "; ".join(out["todo"][:6]))
        JOBS[job].update(state="done", result=out)
        record_task(job, "ro3d", f"RO 3D · {os.path.basename(out.get('assembly') or '')}",
                    [out.get("pdf"), out.get("assembly"), out.get("mr")], asm=out.get("assembly"))
        log.append("done")
    except (Exception, SystemExit) as ex:
        traceback.print_exc()
        msg = str(ex)
        if "not connected to server" in msg.lower():
            msg = "Solid Edge COM link dropped (" + msg[:80] + "). Press Build again; if it repeats, close and reopen Solid Edge."
        JOBS[job].update(state="failed", error=msg[:300])
        log.append("FAILED: " + msg[:300])
    finally:
        try:
            import se_common as se
            se._app = None                  # this thread's apartment ends here; the proxy must not outlive it
            pythoncom.CoUninitialize()
        except Exception:
            pass


# ---------------------------------------------------------------- civil layout from a saved proposal
@app.route("/api/civil/plan")
def api_civil_plan():
    """Units with footprints + block layout for a saved proposal (editable in the UI before drawing)."""
    pid = request.args.get("proposal", "").strip()
    if not pid:
        return jsonify(error="proposal id missing"), 400
    scheme = request.args.get("scheme", "block")
    opts = {k: request.args.get(k) for k in ("H1", "dewatering", "recovery", "Q", "site_L", "site_W", "ro_reject", "dt_orient", "fill_open", "daf_qty", "layout", "underground", "country", "room_area", "rev") if request.args.get(k)}
    try:
        p = _proposal_full(pid)                        # saved proposal, or a manual project (MAN-...)
        if scheme == "rows":
            import civil_layout as cl
            plan = cl.plan_from_proposal(p)
        else:
            import civil_dwg as cd
            if opts.get("Q"):
                plan = cd.layout_block(cd.std_sizes(float(opts["Q"]), float(opts.get("H1") or 8.0), opts, p))
            else:
                plan = cd.plan_from_proposal(p, opts)
        plan["scheme_id"] = scheme
        return jsonify(plan)
    except Exception as ex:
        traceback.print_exc()
        return jsonify(error=str(ex)[:300]), 500


def run_civil(job, plan, out_root):
    log = JOBS[job]["log"]
    try:
        import pythoncom
        pythoncom.CoInitialize()
        pid = str((plan.get("proposal") or {}).get("id") or f"Q{int(float(plan.get('Q') or 0))}" or "PROPOSAL").replace("/", "-")
        out_dir = os.path.join(out_root, "CIVIL", pid)
        if plan.get("scheme_id", "block") == "rows":
            import se_common as se
            import civil_layout as cl
            log.append("laying out the units in process rows ...")
            plan = cl.layout(plan)
            log.append("connecting to Solid Edge ...")
            se._app = None
            se.connect(visible=True)
            log.append(f"drawing {len(plan['units'])} units on the WTT A3 template ...")
            out = cl.draw_plan(plan, out_dir)
            log.append(f"drawing saved: {out['dft']}")
        else:
            import civil_dwg as cd
            log.append("packing the WTT standard block (common-wall RCC tanks) ...")
            # areas come from the plan (the UI updates a unit's area when its L or W is edited); recomputing
            # from packed sizes would grow the block on every redraw because packing fills columns
            svc = next((u for u in plan["units"] if u.get("key") == "svc"), None)
            if svc and svc.get("L") not in (None, ""):                          # its L is the right-end strip width
                plan.setdefault("options", {})["service_w"] = svc["L"]
            plan["units"] = [u for u in plan["units"] if u.get("key") != "svc"]   # re-derived by the packer
            plan = cd.layout_block(plan)
            log.append(f"block {plan['block']['W']} x {plan['block']['H']} m; drawing the DWG in BricsCAD ...")
            out = cd.draw_dwg(plan, out_dir, log=log.append, live=True)
            log.append(f"drawing saved: {out['dwg']}")
        out["plan"] = plan
        JOBS[job].update(state="done", result=out)
        pr_ = plan.get("proposal") or {}
        record_task(job, "civil", f"Civil layout · {pr_.get('customer') or ''} · {pr_.get('id') or ''}",
                    [out.get("pdf"), out.get("dwg"), out.get("xlsx")], extra=dict(proposal=pr_.get("id")))
        log.append("done")
    except (Exception, SystemExit) as ex:
        traceback.print_exc()
        JOBS[job].update(state="failed", error=str(ex)[:300])
        log.append("FAILED: " + str(ex)[:300])
    finally:
        try:
            import se_common as se
            se._app = None
            pythoncom.CoUninitialize()
        except Exception:
            pass


@app.route("/api/civil/draw", methods=["POST"])
def api_civil_draw():
    body = request.get_json(force=True)
    plan = body.get("plan")
    if not plan or not plan.get("units"):
        return jsonify(error="plan with units missing"), 400
    job = uuid.uuid4().hex[:8]
    JOBS[job] = dict(state="running", kind="civil", log=[], result=None, error=None, started=time.time())
    threading.Thread(target=run_civil, args=(job, plan, body.get("out") or OUT_ROOT), daemon=True).start()
    return jsonify(job=job)


@app.route("/api/civil/pdf/<job>")
def api_civil_pdf(job):
    """The BricsCAD-exported PDF of the drawing, served inline for the in-app viewer."""
    j = JOBS.get(job) or {}
    pdf = ((j.get("result") or {}).get("pdf")) if j.get("state") == "done" else None
    if not pdf or not os.path.exists(pdf):
        return jsonify(error="no pdf"), 404
    return send_file(pdf, mimetype="application/pdf", as_attachment=False, download_name=os.path.basename(pdf))


@app.route("/api/civil/preview/<job>")
def api_civil_preview(job):
    j = JOBS.get(job) or {}
    png = ((j.get("result") or {}).get("png")) if j.get("state") == "done" else None
    if not png or not os.path.exists(png):
        return jsonify(error="no preview"), 404
    return send_file(png, mimetype="image/png")


# ---------------------------------------------------------------- hydraulic flow diagram (animated sheets + draft PDF)
@app.route("/api/hydraulic/sheets")
def api_hydraulic_sheets():
    """System-wise hydraulic flow sheets of a saved proposal as animated SVG (flow dashes run along the lines)."""
    pid = request.args.get("proposal", "").strip()
    if not pid:
        return jsonify(error="proposal id missing"), 400
    mode = "combined" if request.args.get("mode") == "combined" else "system"
    try:
        import hydraulic_set as hs
        p = _proposal_full(pid)
        return jsonify(proposal=pid, customer=p.get("customer") or "", mode=mode,
                       sheets=[dict(code=s["code"], title=s["title"], generic=s.get("generic", False), kind=s.get("kind"), svg=s["svg"])
                               for s in hs.sheets(p, mode=mode)])
    except (Exception, SystemExit) as ex:
        traceback.print_exc()
        return jsonify(error=str(ex)[:300]), 500


@app.route("/api/hydraulic/pdf")
def api_hydraulic_pdf():
    """Draft PDF set (one A3 page per system, static) under AI-DESIGNS\\UI\\HYDRAULIC\\<proposal>, opened inline."""
    pid = request.args.get("proposal", "").strip()
    if not pid:
        return jsonify(error="proposal id missing"), 400
    mode = "combined" if request.args.get("mode") == "combined" else "system"
    try:
        import hydraulic_set as hs
        p = _proposal_full(pid)
        name = f"{pid}-HYDRAULIC-FLOW-DRAWING" + ("-ALL-SYSTEMS-A1" if mode == "combined" else "") + "-DRAFT"
        folder = os.path.join(OUT_ROOT, "HYDRAULIC", pid)
        try:
            path, titles = hs.set_pdf(p, folder, name, title="HYDRAULIC FLOW DRAWING", mode=mode)
        except Exception:                                 # the previous copy is open / locked: write a new one
            path, titles = hs.set_pdf(p, folder, name + time.strftime("-%H%M%S"), title="HYDRAULIC FLOW DRAWING", mode=mode)
        job = uuid.uuid4().hex[:8]
        what = "all systems, A1" if mode == "combined" else f"{len(titles)} sheets"
        record_task(job, "hydraulic", f"Hydraulic flow drawing (draft) · {p.get('customer') or ''} · {what}", [path],
                    extra=dict(proposal=pid))
        import io
        with open(path, "rb") as fh:                      # sent from memory: the file is never held open (locked)
            data = io.BytesIO(fh.read())
        return send_file(data, mimetype="application/pdf", as_attachment=request.args.get("download") == "1",
                         download_name=os.path.basename(path), max_age=0)
    except (Exception, SystemExit) as ex:
        traceback.print_exc()
        return jsonify(error=str(ex)[:300]), 500


# ---------------------------------------------------------------- P&ID (BricsCAD, WTT RO90 P&ID style)
@app.route("/api/pid/plan", methods=["POST"])
def api_pid_plan():
    """Design (saved costing-tool proposal or a quick capacity) -> P&ID spec: stages, line labels, dosing."""
    import pid_sheet as ps
    b = request.get_json(force=True)
    prop = (b.get("proposal") or "").strip()
    try:
        if b.get("design"):
            d = b["design"]
        elif prop:
            d, _items = ct.from_proposal(prop, project=b.get("project") or None, client=b.get("customer") or None,
                                         hours=float(b.get("hours") or 20))
            d.setdefault("source", f"proposal {prop}")
        else:
            kld = float(b.get("kld") or 0)
            if kld <= 0:
                return jsonify(error="give a proposal or a capacity in KLD"), 400
            inp = dict(kld=kld, tds=float(b.get("tds") or 2000), feed=b.get("feed") or "brackish")
            if b.get("recovery"):
                inp["recovery"] = float(b["recovery"])
            if b.get("project"):
                inp["project"] = b["project"]
            if b.get("customer"):
                inp["client"] = b["customer"]
            d = rs.design(inp)
        opts = dict(customer=b.get("customer") or d.get("client") or "", project=b.get("project") or d.get("project") or "")
        spec = ps.build_spec(d, opts)
        return jsonify(design=d, spec=ps.public_spec(spec))
    except (Exception, SystemExit) as ex:
        traceback.print_exc()
        return jsonify(error=str(ex)[:300]), 500


def run_pid(job, design, opts):
    log = JOBS[job]["log"]
    try:
        import pythoncom
        import pid_sheet as ps
        import pid_ro
        import pid_wizard as pw
        pythoncom.CoInitialize()
        spec = ps.build_spec(design, opts)
        proj = re.sub(r"[^A-Za-z0-9_-]+", "-", spec["project"] or "WTT-XXXX").strip("-")
        out_dir = os.path.join(os.path.dirname(OUT_ROOT), f"{proj}-RO-{int(round(float(spec['kld'] or 0)))}KLD", "PID")
        log.append(f"{spec['title']}: {len(spec['stages'])} stage(s), {len(spec['dosing'])} dosing pump(s)")
        area = dict(code=300, title="RO SYSTEM")
        area["rows"] = pw.ro_rows(area, spec)
        tb = dict(customer=spec["customer"] or "-", project=spec["project"], drawn=opts.get("drawn") or "-", rev="00",
                  subject="RO PLANT P&ID", notes="1. FIRST ISSUE FOR APPROVAL")
        out = pid_ro.draw_ro(spec, area, out_dir, dict(tb=tb, sheet="01 of 01", next_area=None), log=log.append, live=True)
        out["drawing_no"] = f"{spec['project']}-300"
        out["tags"] = len(area["rows"])
        out["spec"] = ps.public_spec(spec)
        out["out_dir"] = out_dir
        JOBS[job].update(state="done", result=out)
        record_task(job, "pid", f"P&ID · {spec['customer'] or spec['project']} · {spec['title']}", [out.get("pdf"), out.get("dwg")])
        log.append("done")
    except (Exception, SystemExit) as ex:
        traceback.print_exc()
        JOBS[job].update(state="failed", error=str(ex)[:300])
        log.append("FAILED: " + str(ex)[:300])
    finally:
        try:
            pythoncom.CoUninitialize()
        except Exception:
            pass


@app.route("/api/pid/draw", methods=["POST"])
def api_pid_draw():
    b = request.get_json(force=True)
    d = b.get("design")
    if not d or not d.get("array"):
        return jsonify(error="load a design first"), 400
    opts = {k: b.get(k) for k in ("customer", "project", "title", "feed_from", "reject_to", "perm_to", "series") if b.get(k)}
    opts["drawn"] = "".join(w[0] for w in str(session.get("name") or "").split()[:2]).upper() or "-"
    job = uuid.uuid4().hex[:8]
    JOBS[job] = dict(state="running", kind="pid", log=[], result=None, error=None, started=time.time())
    threading.Thread(target=run_pid, args=(job, d, opts), daemon=True).start()
    return jsonify(job=job)


PROP_CACHE = {}


def _proposal_full(pid):
    import manual_project
    if manual_project.is_manual(pid):          # typed in Design Studio: read fresh, it may have just been edited
        return manual_project.proposal(pid)
    if pid not in PROP_CACHE:
        ct.ensure_login()
        PROP_CACHE[pid] = ct.proposal(pid)
    return PROP_CACHE[pid]


# ---------------------------------------------------------------- manual projects (no saved proposal)


@app.route("/api/manual", methods=["GET"])
def api_manual_list():
    import manual_project
    return jsonify(projects=manual_project.listing())


@app.route("/api/erp/datasheets", methods=["GET"])
def api_erp_datasheets():
    """ERP Detail datasheets (erp.wttint.com, read only) as an input source: ids ERPDS-<name>"""
    import erp_datasheet
    try:
        return jsonify(datasheets=erp_datasheet.listing())
    except Exception as ex:
        return jsonify(error=f"ERP: {ex}", datasheets=[]), 502


@app.route("/api/erp/pids", methods=["GET"])
def api_erp_pids():
    """ERP P&ID records (erp.wttint.com/app/pid, read only) as an Electrical input source: ids ERPPID-<name>"""
    import erp_pid
    try:
        return jsonify(pids=erp_pid.listing())
    except Exception as ex:
        return jsonify(error=f"ERP: {ex}", pids=[]), 502


@app.route("/api/elec/imports", methods=["GET"])
def api_elec_imports():
    """Excel motor / instrument lists imported for the Electrical module: ids XLSIMP-<stamp>"""
    import elec_import
    return jsonify(imports=elec_import.listing())


@app.route("/api/elec/import", methods=["POST"])
def api_elec_import():
    """upload a 'Motors and Instruments list' workbook (sheets Motors / Instruments) -> stored import id"""
    import tempfile
    import elec_import
    f = request.files.get("file")
    if not f or not f.filename.lower().endswith((".xlsx", ".xlsm")):
        return jsonify(error="choose an .xlsx file (sheets 'Motors' and 'Instruments')"), 400
    tmp = os.path.join(tempfile.gettempdir(), "wtt_elec_import_" + uuid.uuid4().hex[:8] + ".xlsx")
    try:
        f.save(tmp)
        d = elec_import.parse(tmp, f.filename)
        return jsonify(id=d["id"], motors=len(d["motors"]), instruments=len(d["instruments"]), imports=elec_import.listing())
    except Exception as ex:
        traceback.print_exc()
        return jsonify(error=f"could not read the workbook: {str(ex)[:200]}"), 400
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


@app.route("/api/manual/catalog")
def api_manual_catalog():
    import manual_project
    flow = float(request.args.get("flow") or 1000)
    hours = float(request.args.get("hours") or 24)
    return jsonify(systems=manual_project.catalog(flow, hours))


@app.route("/api/manual/<pid>", methods=["GET"])
def api_manual_get(pid):
    import manual_project
    try:
        return jsonify(project=manual_project.load(pid))
    except OSError:
        return jsonify(error="no such manual project"), 404


@app.route("/api/manual", methods=["POST"])
def api_manual_save():
    """create / update a manual project: {id?, customer, project, plant_type, flow, hours, systems:[...]}"""
    import manual_project
    b = request.get_json(force=True) or {}
    if not float(b.get("flow") or 0):
        return jsonify(error="flow (m3/day) is needed"), 400
    if not any(s.get("on", True) for s in b.get("systems") or []):
        return jsonify(error="switch on at least one system"), 400
    m = manual_project.save(b)
    for k in [k for k in RO_SPEC if k[0] == m["id"]]:      # RO sheets re-sized from the edited capacity
        RO_SPEC.pop(k, None)
    return jsonify(project=m)


MANUAL_PREVIEW = threading.Lock()


@app.route("/api/manual/preview", methods=["POST"])
def api_manual_preview():
    """The real P&ID sheet of the area that holds one system of a manual project as it is being edited (not saved):
    drawn by pid_plant in BricsCAD into AI-DESIGNS/UI/work/manual_preview, closed again, PNG returned.
    {project: {...editor state...}, system: key}"""
    import shutil
    import manual_project
    import pid_plant
    import pid_systems as psys
    import pid_wizard as pw
    b = request.get_json(force=True) or {}
    m = dict(b.get("project") or {})
    key = b.get("system")
    if not MANUAL_PREVIEW.acquire(blocking=False):
        return jsonify(error="a preview is already being drawn - try again in a few seconds"), 409
    try:
        import pythoncom
        pythoncom.CoInitialize()
        m["id"] = m.get("id") or "MAN-PREVIEW"
        p = manual_project.to_proposal(m)
        var = next((s.get("variant") for s in m.get("systems") or [] if s.get("key") == key), None)
        name = manual_project.names(key, var)[0] if key in manual_project.BY_KEY else None
        areas = [a for a in psys.proposal_areas(p) if a["kind"] == "plant"]
        area = next((a for a in areas if any(s["name"] == name for s in a["systems"])), areas[0] if areas else None)
        if not area:
            return jsonify(error="no plant system switched on (RO sheets are drawn from the RO design)"), 400
        area = dict(area, src_code=area["code"])
        flow = float(m.get("flow") or 0)
        pw.apply_rows(area, pw.area_rows(area, flow))
        out = os.path.join(OUT_ROOT, "work", "manual_preview")
        os.makedirs(out, exist_ok=True)
        proj = m.get("project") or "PREVIEW"
        ctx = dict(tb=dict(customer=m.get("customer") or "-", project=proj), project=proj, sheet="PREVIEW", flow=flow)
        r = pid_plant.draw_area(area, out, ctx, log=lambda s: None, live=False)
        if not r.get("png"):
            return jsonify(error="BricsCAD drew the sheet but the picture export failed"), 500
        for f in os.listdir(out):                                  # keep only the newest few previews
            if f.startswith("preview_") and os.path.getmtime(os.path.join(out, f)) < time.time() - 600:
                try:
                    os.remove(os.path.join(out, f))
                except OSError:
                    pass
        dst = f"preview_{uuid.uuid4().hex[:8]}.png"
        shutil.copyfile(r["png"], os.path.join(out, dst))
        return jsonify(png=f"/api/manual-preview/{dst}", area=area["title"], code=area["code"],
                       systems=[s["name"] for s in area["systems"]])
    except Exception as ex:
        traceback.print_exc()
        return jsonify(error=f"preview failed: {str(ex)[:160]}"), 500
    finally:
        MANUAL_PREVIEW.release()


@app.route("/api/manual-preview/<name>")
def api_manual_preview_png(name):
    if not re.fullmatch(r"preview_[0-9a-f]{8}\.png", name):
        return jsonify(error="bad name"), 400
    return send_file(os.path.join(OUT_ROOT, "work", "manual_preview", name), mimetype="image/png")


@app.route("/api/manual/<pid>", methods=["DELETE"])
def api_manual_delete(pid):
    import manual_project
    return jsonify(ok=manual_project.delete(pid))


def _project_no(p, given=None):
    if given:
        return given
    if p.get("project") and p["project"] not in ("-", "—"):
        return p["project"]
    for s in ((p.get("draft") or {}).get("fixedROSlots") or {}).values():
        m = re.search(r"WTT-?\s?(\d{4})", str((s or {}).get("attachmentName") or ""), re.I)
        if m:
            return "WTT-" + m.group(1)
    return p.get("proposal_id") or "WTT-XXXX"


@app.route("/api/pid/areas", methods=["POST"])
def api_pid_areas():
    """Wizard steps 1-3: saved proposal -> WTT P&ID areas (100 pretreatment, 900 MBR, 300 RO ...) with the
    editable equipment rows of every plant area (RO areas get theirs from /api/pid/ro_rows)."""
    import pid_systems as psys
    import pid_wizard as pw
    b = request.get_json(force=True)
    prop = (b.get("proposal") or "").strip()
    if not prop:
        return jsonify(error="proposal missing"), 400
    try:
        p = _proposal_full(prop)
        areas = psys.proposal_areas(p)
        f = (p.get("draft") or {}).get("fields") or {}
        out = []
        for a in areas:
            row = dict(code=a["code"], title=a["title"].upper(), kind=a["kind"], systems=[s["name"].title() for s in a["systems"]],
                       slot=a.get("slot"))
            if a["kind"] == "plant":
                row["rows"] = pw.area_rows(a, float(f.get("flow") or 0))
            out.append(row)
        drawn = "".join(w[0] for w in str(session.get("name") or "").split()[:2]).upper()
        return jsonify(areas=out, customer=p.get("customer") or "", project=_project_no(p), flow=f.get("flow"),
                       plant_type=p.get("plant_type") or f.get("plant-type"), drawn=drawn)
    except (Exception, SystemExit) as ex:
        traceback.print_exc()
        return jsonify(error=str(ex)[:300]), 500


RO_SPEC = {}          # (proposal, code) -> pid_sheet spec, shared by /api/pid/ro_rows and the drawing job


def _ro_spec(prop, code, project, customer, slot=None):
    import pid_sheet as ps
    import pid_systems as psys
    key = (prop, int(code))
    if key not in RO_SPEC:
        d, _items = ct.from_proposal(prop, slot=slot or psys.RO_KIND.get(int(code), "RO"), project=project, client=customer, hours=20)
        RO_SPEC[key] = ps.build_spec(d, dict(customer=customer, project=project, series=int(code) + 1))
    return RO_SPEC[key]


@app.route("/api/pid/ro_rows", methods=["POST"])
def api_pid_ro_rows():
    """Wizard step 3 for an RO / RRO / NF sheet: equipment rows from the proposal's RO design."""
    import pid_wizard as pw
    b = request.get_json(force=True)
    try:
        prop, code = (b.get("proposal") or "").strip(), int(b.get("code") or 300)
        spec = _ro_spec(prop, code, b.get("project") or None, b.get("customer") or None, b.get("slot"))
        rows = pw.ro_rows(dict(code=int(b.get("new_code") or code)), spec)
        return jsonify(rows=rows, kld=spec.get("kld"), stages=[s["vessels"] for s in spec["stages"]])
    except (Exception, SystemExit) as ex:
        traceback.print_exc()
        return jsonify(error=str(ex)[:300]), 500


@app.route("/api/pid/datasheet", methods=["POST"])
def api_pid_datasheet():
    """Wizard 'System data' step: the P&ID automation data sheet of every system of each picked area, pre-filled
    from the proposal and the current equipment rows (pid_datasheet.build)."""
    import pid_datasheet as pds
    import pid_systems as psys
    b = request.get_json(force=True)
    try:
        p = _proposal_full((b.get("proposal") or "").strip())
        by_code = {a["code"]: a for a in psys.proposal_areas(p)}
        flow = float(((p.get("draft") or {}).get("fields") or {}).get("flow") or 0)
        out = []
        for a in b.get("areas") or []:
            src = by_code.get(int(a["code"])) or dict(systems=[dict(name=a.get("title") or "")])
            out.append(dict(code=a["code"], datasheet=pds.build(src, a.get("rows") or [], flow)))
        return jsonify(areas=out)
    except (Exception, SystemExit) as ex:
        traceback.print_exc()
        return jsonify(error=str(ex)[:300]), 500


@app.route("/api/pid/datasheet_apply", methods=["POST"])
def api_pid_datasheet_apply():
    """data sheet values -> equipment rows of each area (pump qty / duty+standby / capacity, instruments, dosing,
    blowers, tank capacity) before the Equipment step"""
    import pid_datasheet as pds
    b = request.get_json(force=True)
    try:
        out = []
        for a in b.get("areas") or []:
            rows, _vals = pds.apply(int(a.get("new_code") or a["code"]), a.get("rows") or [], a.get("datasheet") or [],
                                    a.get("kind") or "plant")
            out.append(dict(code=a["code"], rows=rows))
        return jsonify(areas=out)
    except Exception as ex:
        traceback.print_exc()
        return jsonify(error=str(ex)[:300]), 500


def run_pid_set(job, prop, picks, meta):
    """Draw the wizard's sheets one after the other (live in BricsCAD, WTT-0871 standard) and merge them into
    one PDF set.  picks = [{code, new_code, title, rows}] in sheet order (empty = every area of the proposal)."""
    J = JOBS[job]
    log = J["log"]
    try:
        import pythoncom
        import pid_systems as psys
        import pid_wizard as pw
        import pid_plant
        import pid_ro
        pythoncom.CoInitialize()
        p = _proposal_full(prop)
        by_code = {a["code"]: a for a in psys.proposal_areas(p)}
        if not picks:
            picks = [dict(code=c) for c in by_code]
        proj = _project_no(p, meta.get("project"))
        safe = re.sub(r"[^A-Za-z0-9_-]+", "-", proj).strip("-")
        out_dir = os.path.join(os.path.dirname(OUT_ROOT), f"{safe}-{prop}", "PID")
        f = (p.get("draft") or {}).get("fields") or {}
        flow = float(f.get("flow") or 0)
        areas = []
        for pk in picks:
            a = by_code.get(int(pk["code"]))
            if not a:
                continue
            a = dict(a)
            a["code"] = int(pk.get("new_code") or a["code"])
            a["title"] = (pk.get("title") or a["title"]).upper()
            a["src_code"] = int(pk["code"])
            if a["kind"] == "plant":
                pw.apply_rows(a, pk.get("rows") or pw.area_rows(a, flow))
            else:
                a["rows"] = pk.get("rows")
            areas.append(a)
        titles = [a["title"] for a in areas]
        tb = dict(meta.get("title") or {})
        tb.update(customer=tb.get("customer") or meta.get("customer") or p.get("customer") or "-", project=proj)
        tb.setdefault("drawn", meta.get("drawn") or "-")
        sheets = []
        J["result"] = dict(sheets=sheets, out_dir=out_dir)
        for i, a in enumerate(areas):
            sheet = f"{i + 1:02d} of {len(areas):02d}"
            ctx = dict(tb=tb, project=proj, sheet=sheet, flow=flow, prev_area=titles[i - 1] if i else None,
                       next_area=titles[i + 1] if i + 1 < len(titles) else None)
            log.append(f"--- sheet {sheet}: {proj}-{a['code']} {a['title']}")
            if a["kind"] == "ro":
                spec = _ro_spec(prop, a["src_code"], proj, tb["customer"], a.get("slot"))
                if not a.get("rows"):
                    a["rows"] = pw.ro_rows(a, spec)
                r = pid_ro.draw_ro(spec, a, out_dir, ctx, log=log.append, live=True)
            else:
                r = pid_plant.draw_area(a, out_dir, ctx, log=log.append, live=True)
            sheets.append(dict(code=a["code"], title=a["title"], pdf=r.get("pdf"), dwg=r.get("dwg"), drawing_no=r.get("drawing_no") or f"{proj}-{a['code']}"))
            if r.get("pdf"):
                SERVED_FILES.add(os.path.normcase(os.path.abspath(r["pdf"])))
        set_pdf = psys.merge_pdfs([s["pdf"] for s in sheets], os.path.join(out_dir, f"{safe}-P&ID-SET.pdf"))
        data_xlsx = None
        pk_of = {int(pk["code"]): pk for pk in picks}
        ds = [dict(code=a["code"], title=a["title"], datasheet=pk_of.get(a["src_code"], {}).get("datasheet")) for a in areas
              if pk_of.get(a["src_code"], {}).get("datasheet")]
        if ds:                                             # the filled 'P&ID Automation' data sheets (user's format)
            import pid_datasheet as pds
            data_xlsx = pds.write_xlsx(ds, os.path.join(out_dir, f"{safe}-P&ID-DATA-SHEET.xlsx"),
                                       dict(project=proj, drawn=tb.get("drawn"), date=tb.get("date")))
            log.append(f"data sheet: {os.path.basename(data_xlsx)}")
        J["result"].update(set_pdf=set_pdf, pdf=set_pdf, project=proj, data_xlsx=data_xlsx)
        J["state"] = "done"
        record_task(job, "pid", f"P&ID set · {meta.get('customer') or p.get('customer') or ''} · {len(sheets)} sheets",
                    [set_pdf, data_xlsx] + [s["pdf"] for s in sheets] + [s["dwg"] for s in sheets], extra=dict(proposal=prop))
        log.append(f"done: {len(sheets)} sheets, set PDF {os.path.basename(set_pdf or '')}")
    except (Exception, SystemExit) as ex:
        traceback.print_exc()
        J.update(state="failed", error=str(ex)[:300])
        log.append("FAILED: " + str(ex)[:300])
    finally:
        try:
            pythoncom.CoUninitialize()
        except Exception:
            pass


@app.route("/api/pid/draw_set", methods=["POST"])
def api_pid_draw_set():
    b = request.get_json(force=True)
    prop = (b.get("proposal") or "").strip()
    if not prop:
        return jsonify(error="proposal missing"), 400
    picks = b.get("areas") or [dict(code=int(c)) for c in (b.get("codes") or [])]
    meta = dict(customer=b.get("customer"), project=b.get("project"), title=b.get("title") or {},
                drawn="".join(w[0] for w in str(session.get("name") or "").split()[:2]).upper() or "-")
    job = uuid.uuid4().hex[:8]
    JOBS[job] = dict(state="running", kind="pid", log=[], result=None, error=None, started=time.time())
    threading.Thread(target=run_pid_set, args=(job, prop, picks, meta), daemon=True).start()
    return jsonify(job=job)


@app.route("/api/pid/pdf/<job>")
def api_pid_pdf(job):
    """sheet i or the set; ?theme=bright|dark -> WTT theme copy made on demand (pdf_theme), ?download=1 as a file"""
    j = JOBS.get(job) or {}
    res = j.get("result") or {}
    i = request.args.get("i")
    pdf = None
    if i is not None and str(i).isdigit() and int(i) < len(res.get("sheets") or []):
        pdf = res["sheets"][int(i)].get("pdf")
    if not pdf or not os.path.exists(pdf):
        pdf = res.get("pdf") if j.get("state") == "done" else None
    if not pdf or not os.path.exists(pdf):
        return jsonify(error="no pdf"), 404
    theme = request.args.get("theme")
    if theme in ("bright", "dark"):
        import pdf_theme
        out = os.path.splitext(pdf)[0] + ("-WTT-THEME.pdf" if theme == "bright" else "-WTT-THEME-DARK.pdf")
        try:
            if not os.path.exists(out) or os.path.getmtime(out) < os.path.getmtime(pdf):
                pdf_theme.themed(pdf, out, theme)
            pdf = out
        except Exception as ex:
            traceback.print_exc()
            return jsonify(error="theme PDF failed: " + str(ex)[:200]), 500
    return send_file(pdf, mimetype="application/pdf", as_attachment=bool(request.args.get("download")), download_name=os.path.basename(pdf))


@app.route("/api/pid/xlsx/<job>")
def api_pid_xlsx(job):
    """the filled P&ID automation data sheets of a set"""
    x = ((JOBS.get(job) or {}).get("result") or {}).get("data_xlsx")
    if not x or not os.path.exists(x):
        return jsonify(error="no data sheet"), 404
    return send_file(x, as_attachment=True, download_name=os.path.basename(x))


# ---------------------------------------------------------------- electrical: starter calculation -> SLD + power wiring
def _elec_calc(panels, plc=None):
    """starter calculation per panel + (step 'Panels & PLC') the PLC I/O, cards, communication, enclosure size and BOM
    (elec_plc.design); the first panel holds the CPU unless the engineer picked another"""
    import elec_starter as es
    import elec_plc as ep
    out = []
    has_cpu = any((p.get("plc_role") or "") == "cpu" for p in panels)
    for i, p in enumerate(panels):
        c = es.calc_panel(dict(p, motors=[m for m in (p.get("motors") or []) if str(m.get("desc") or "").strip()]))
        if not c.get("plc_role"):
            c["plc_role"] = "cpu" if (i == 0 and not has_cpu) else "remote"
        try:
            c["design"] = ep.design(c, plc or {})
        except Exception as ex:                                  # never lose the starter calculation over it
            traceback.print_exc()
            c["design"] = dict(error=str(ex)[:200])
        try:                                                     # pages of the EPLAN set (power + control / PLC / GA)
            import elec_plc_draw as epd
            import elec_sld
            f = c["feeders"]
            n_mot = max(1, len(elec_sld.motor_pages(f)))
            if ep.is_jb(c):                                      # junction box: title + inner GA + JB pages
                c["pages"] = 1 + len(epd.ga_plan(c)) + len(epd.jb_page_plan(c))
                c["jb"] = True
            else:
                # cover + main incoming + distribution block (several power pages) + earthing + power pages + control / PLC + GA
                c["pages"] = (1 + 1 + (1 if n_mot > 1 else 0) + 1 + n_mot + len(epd.page_plan(c)) + len(epd.ga_plan(c))) if f else 0
        except Exception:
            c["pages"] = None
        out.append(c)
    return out


@app.route("/api/elec/panels", methods=["POST"])
def api_elec_panels():
    """Step 1 -> 2: saved proposal -> panels (pretreatment / filtration / dewatering ...) with one editable motor row
    per installed motor (standby included, store standby not), sized by the WTT starter-calculation rules."""
    import elec_starter as es
    b = request.get_json(force=True)
    prop = (b.get("proposal") or "").strip()
    if not prop:
        return jsonify(error="proposal missing"), 400
    try:
        import erp_pid
        import elec_import
        if erp_pid.is_pid(prop) or elec_import.is_imp(prop):   # ERP P&ID / imported Excel list: motors + instruments directly
            panels, warns, m = (erp_pid if erp_pid.is_pid(prop) else elec_import).panels(prop)
            drawn = "".join(w[0] for w in str(session.get("name") or "").split()[:2]).upper()
            return jsonify(panels=panels, calc=_elec_calc(panels), warnings=warns, customer=m["customer"], project=m["project"],
                           plant_type="", flow=None, drawn=drawn, options=_elec_options(), source=m)
        p = _proposal_full(prop)
        proj = _project_no(p)
        panels, warns = es.proposal_panels(p, prop, proj)
        f = (p.get("draft") or {}).get("fields") or {}
        drawn = "".join(w[0] for w in str(session.get("name") or "").split()[:2]).upper()
        # the page edits `panels` (inputs only) and shows `calc`; computed values never travel back as inputs
        return jsonify(panels=panels, calc=_elec_calc(panels), warnings=warns, customer=p.get("customer") or "", project=proj,
                       plant_type=p.get("plant_type") or f.get("plant-type") or "", flow=f.get("flow"), drawn=drawn, options=_elec_options())
    except (Exception, SystemExit) as ex:
        traceback.print_exc()
        return jsonify(error=str(ex)[:300]), 500


def _elec_options():
    """choices of the Panels and PLC steps (PLC models as bought, makes, ERP enclosure sizes, signals)"""
    import elec_plc as ep
    return dict(families=[dict(key=k, name=v["name"], make=ep.MAKE_OF.get(k, ""), cpu=v["cpu"][0], remote=v["remote"])
                          for k, v in ep.FAMILIES.items()],
                encl_makes=ep.ENCL_MAKES, swg_makes=ep.SWG_MAKES, vfd_makes=ep.VFD_MAKES, signals=ep.SIGNALS,
                kinds={k: v[1] for k, v in ep.INSTR.items()},
                sizes=[f"WM:{w}x{h}x{d}" for w, h, d in ep.WM_SIZES] + [f"FM:{w}x{h}x{d}" for w, h, d in ep.FM_SIZES])


@app.route("/api/elec/options")
def api_elec_options():
    try:
        return jsonify(_elec_options())
    except (Exception, SystemExit) as ex:
        traceback.print_exc()
        return jsonify(error=str(ex)[:300]), 500


@app.route("/api/elec/calc", methods=["POST"])
def api_elec_calc():
    """recalculate the edited motor rows (kW, voltage, starter, overrides) -> feeders + incomer per panel"""
    try:
        b = request.get_json(force=True)
        return jsonify(calc=_elec_calc(b.get("panels") or [], b.get("plc")))
    except Exception as ex:
        traceback.print_exc()
        return jsonify(error=str(ex)[:300]), 500


def run_elec(job, prop, panels, meta):
    """starter calculation workbook + one DWG per panel (SLD + power wiring sheets, live in BricsCAD) + PDF set"""
    J = JOBS[job]
    log = J["log"]
    try:
        import pythoncom
        import elec_sld
        import elec_starter as es
        import pid_systems as psys
        pythoncom.CoInitialize()
        proj = meta.get("project") or "WTT-XXXX"
        safe = re.sub(r"[^A-Za-z0-9_-]+", "-", proj).strip("-")
        out_dir = os.path.join(os.path.dirname(OUT_ROOT), f"{safe}-{prop}" if prop and prop != safe else safe, "ELECTRICAL")
        os.makedirs(out_dir, exist_ok=True)
        calc = _elec_calc(panels, meta.get("plc"))
        xlsx = es.write_xlsx(calc, os.path.join(out_dir, f"{safe}-STARTER CALCULATION.xlsx"),
                             dict(project=proj, customer=meta.get("customer"), proposal=prop, plant=meta.get("industry")))
        try:
            import elec_plc_xlsx
            elec_plc_xlsx.add_sheets(xlsx, calc, dict(project=proj, customer=meta.get("customer")))
        except Exception as ex:
            traceback.print_exc()
            log.append(f"PLC / BOM sheets not written: {str(ex)[:120]}")
        log.append(f"starter calculation + I/O list + panel BOM: {os.path.basename(xlsx)}")
        sheets, done, theme, link_sets, ferrules = [], [], [], [], []
        J["result"] = dict(sheets=sheets, panels=done, xlsx=xlsx, out_dir=out_dir)
        meta["all_panels"] = []
        import elec_plc as ep
        drawn = [c for c in calc if c["feeders"] or ep.is_jb(c)]
        meta["main_panel"] = next((c["name"] for c in drawn if c["feeders"]), None) or "MAIN PANEL"
        for c in calc:
            if not c["feeders"] and not ep.is_jb(c):
                continue
            d = c.get("design") or {}
            cards = (d.get("plc") or {}).get("cards") or []
            meta["all_panels"].append(dict(name=c["name"], role=c.get("plc_role") or "remote", cards=len(cards),
                                           head=cards[0]["code"] if cards else None, cpu=cards[0]["code"] if cards and cards[0]["kind"] == "CPU" else None,
                                           family_name=(d.get("plc") or {}).get("family_name"),
                                           hmi=((d.get("comm") or {}).get("hmi") or {}).get("name")))
        skip = {p.get("name") for p in panels if p.get("draw") is False}   # unticked in the wizard: calculated, not drawn
        num = {c["name"]: k + 1 for k, c in enumerate(drawn)}               # drawing no stays fixed whatever is ticked
        for i, pan in enumerate(calc):
            if not pan["feeders"] and not ep.is_jb(pan):
                log.append(f"{pan['name']}: no motors, no instruments - skipped")
                continue
            if pan["name"] in skip:
                log.append(f"{pan['name']}: not ticked for drawing - skipped (still in the starter calculation)")
                continue
            if ep.is_jb(pan):
                log.append(f"--- {pan['name']}: junction box, {len(pan.get('instruments') or [])} instruments (WTT-0871 JB set)")
            else:
                log.append(f"--- {pan['name']}: {len(pan['feeders'])} feeders, incomer {pan['incomer']['text']}")
            r = elec_sld.draw_panel(pan, out_dir, dict(meta, drawing_no=f"{proj}-ELE-{num.get(pan['name'], len(done) + 1)}"), log=log.append, live=True,
                                    index=num.get(pan["name"], len(done) + 1))
            done.append(dict(name=pan["name"], dwg=r["dwg"], pdf=r["pdf"], drawing_no=r["drawing_no"],
                             incomer=pan["incomer"]["text"] if pan["feeders"] else "JB"))
            if r.get("ferrules"):
                ferrules.append((pan["name"], r["ferrules"]))
            for s in r["sheets"]:
                sheets.append(dict(panel=pan["name"], drawing_no=r["drawing_no"], **s))
                if s.get("pdf"):
                    SERVED_FILES.add(os.path.normcase(os.path.abspath(s["pdf"])))
            theme += [s["pdf"] for s in r.get("theme_sheets") or [] if s.get("pdf")]
            if all(s.get("pdf") for s in r["sheets"]):
                link_sets.append(r.get("links") or [])
            else:
                link_sets.append(None)                              # pages missing: page indexes would not line up
        set_pdf = psys.merge_pdfs([s["pdf"] for s in sheets if s.get("pdf")], os.path.join(out_dir, f"{safe}-ELECTRICAL-SET.pdf"))
        theme_pdf = psys.merge_pdfs(theme, os.path.join(out_dir, f"{safe}-ELECTRICAL-SET-WTT-THEME.pdf")) if theme else None
        n_links = 0
        for pdf in (set_pdf, theme_pdf):                              # EPLAN-style links in the merged sets too
            start = 0
            for lks in link_sets:
                if pdf and lks is not None:
                    n_links += elec_sld.add_links(pdf, [dict(page=start + i, links=lk) for i, lk in enumerate(lks)], offset=start)
                start += len(lks or [])
                if lks is None:
                    break
        log.append(f"PDF links in the set: {n_links}")
        fer_xlsx = None
        if ferrules:                                                  # ferrule / wire-number list (electrical team 2026-11-03)
            try:
                import elec_ferrule
                fer_xlsx = elec_ferrule.write_xlsx(ferrules, os.path.join(out_dir, f"{safe}-FERRULE LIST.xlsx"),
                                                   dict(project=proj, customer=meta.get("customer")))
                elec_ferrule.add_sheets(xlsx, ferrules, dict(project=proj, customer=meta.get("customer")))
                log.append(f"ferrule list: {sum(len(r) for _, r in ferrules)} wires -> {os.path.basename(fer_xlsx)}")
            except Exception as ex:
                traceback.print_exc()
                log.append(f"ferrule list not written: {str(ex)[:120]}")
        J["result"].update(set_pdf=set_pdf, pdf=set_pdf, theme_pdf=theme_pdf, project=proj, ferrule_xlsx=fer_xlsx)
        J["state"] = "done"
        record_task(job, "elec", f"Electrical · {meta.get('customer') or ''} · {len(done)} panels · {len(sheets)} sheets",
                    [set_pdf, theme_pdf, xlsx, fer_xlsx] + [d["dwg"] for d in done], extra=dict(proposal=prop))
        log.append(f"done: {len(done)} panels, {len(sheets)} sheets, set PDF {os.path.basename(set_pdf or '')}")
    except (Exception, SystemExit) as ex:
        traceback.print_exc()
        J.update(state="failed", error=str(ex)[:300])
        log.append("FAILED: " + str(ex)[:300])
    finally:
        try:
            pythoncom.CoUninitialize()
        except Exception:
            pass


@app.route("/api/elec/draw", methods=["POST"])
def api_elec_draw():
    b = request.get_json(force=True)
    panels = b.get("panels") or []
    if not panels:
        return jsonify(error="no panels"), 400
    if all(p.get("draw") is False for p in panels):
        return jsonify(error="tick at least one panel to draw"), 400
    if any(j.get("kind") in ("pid", "elec", "civil") and j.get("state") == "running" for j in JOBS.values()):
        return jsonify(error="BricsCAD is busy with another drawing job - wait for it to finish"), 409
    meta = dict(b.get("title") or {})
    meta.setdefault("drawn", "".join(w[0] for w in str(session.get("name") or "").split()[:2]).upper() or "-")
    meta["plc"] = b.get("plc") or {}
    job = uuid.uuid4().hex[:8]
    JOBS[job] = dict(state="running", kind="elec", log=[], result=None, error=None, started=time.time())
    threading.Thread(target=run_elec, args=(job, (b.get("proposal") or "").strip(), panels, meta), daemon=True).start()
    return jsonify(job=job)


@app.route("/api/elec/pdf/<job>")
def api_elec_pdf(job):
    res = (JOBS.get(job) or {}).get("result") or {}
    i, p = request.args.get("i"), request.args.get("p")
    sheets, panels = res.get("sheets") or [], res.get("panels") or []
    if p is not None and str(p).isdigit() and int(p) < len(panels):       # one panel's whole set (its own merged PDF)
        pdf = panels[int(p)].get("pdf")
    else:
        pdf = sheets[int(i)].get("pdf") if i is not None and str(i).isdigit() and int(i) < len(sheets) else res.get("set_pdf")
    if request.args.get("theme") or request.args.get("dark"):               # WTT theme: bright, or dark made from it
        pdf = res.get("theme_pdf")
    if request.args.get("dark") and pdf and os.path.exists(pdf):
        import elec_sld
        dark = os.path.splitext(pdf)[0] + "-DARK.pdf"
        try:
            if not os.path.exists(dark) or os.path.getmtime(dark) < os.path.getmtime(pdf):
                elec_sld.dark_pdf(pdf, dark)
            res.setdefault("dark_pdfs", {})[pdf] = dark
            pdf = dark
        except Exception as ex:
            traceback.print_exc()
            return jsonify(error="dark PDF failed: " + str(ex)[:200]), 500
    if not pdf or not os.path.exists(pdf):
        return jsonify(error="no pdf"), 404
    return send_file(pdf, mimetype="application/pdf", as_attachment=bool(request.args.get("download")), download_name=os.path.basename(pdf))


@app.route("/api/elec/xlsx/<job>")
def api_elec_xlsx(job):
    x = ((JOBS.get(job) or {}).get("result") or {}).get("xlsx")
    if not x or not os.path.exists(x):
        return jsonify(error="no workbook"), 404
    return send_file(x, as_attachment=True, download_name=os.path.basename(x))


@app.route("/api/elec/ferrule/<job>")
def api_elec_ferrule(job):
    x = ((JOBS.get(job) or {}).get("result") or {}).get("ferrule_xlsx")
    if not x or not os.path.exists(x):
        return jsonify(error="no ferrule list"), 404
    return send_file(x, as_attachment=True, download_name=os.path.basename(x))


# ---------------------------------------------------------------- finished-task history (persists across restarts)
HISTORY_FILE = os.path.join(WORK, "task_history.json")
SERVED_FILES = set()            # PDFs produced by jobs; only these are served by /api/file


def _load_history():
    try:
        with open(HISTORY_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def record_task(job, kind, title, files, asm=None, extra=None):
    """Append a finished task (newest first, 200 kept) and allow its PDFs to be served."""
    files = [p for p in files if p and os.path.isfile(p)]
    for p in files:
        if p.lower().endswith(".pdf"):
            SERVED_FILES.add(os.path.normcase(os.path.abspath(p)))
    j = JOBS.get(job) or {}
    hist = _load_history()
    hist.insert(0, dict(id=job, kind=kind, title=title, asm=asm, files=files, state=j.get("state", "done"),
                        when=time.strftime("%d-%m-%Y %H:%M"), seconds=round(time.time() - j.get("started", time.time())), **(extra or {})))
    try:
        with open(HISTORY_FILE, "w", encoding="utf-8") as f:
            json.dump(hist[:200], f, indent=1)
    except Exception:
        pass


for _t in _load_history():
    for _p in _t.get("files") or []:
        if str(_p).lower().endswith(".pdf"):
            SERVED_FILES.add(os.path.normcase(os.path.abspath(_p)))


DRAFTS = os.path.join(WORK, "drafts")


def _draft_path(did):
    return os.path.join(DRAFTS, re.sub(r"[^A-Za-z0-9_-]", "", did) + ".json")


@app.route("/api/drafts", methods=["GET"])
def api_drafts():
    """saved wizard drafts (state before Generate) for the list views: ?kinds=elec,pid"""
    kinds = [k for k in (request.args.get("kinds") or "").split(",") if k]
    out = []
    if os.path.isdir(DRAFTS):
        for fn in os.listdir(DRAFTS):
            try:
                with open(os.path.join(DRAFTS, fn), encoding="utf-8") as f:
                    d = json.load(f)
            except Exception:
                continue
            if not kinds or d.get("kind") in kinds:
                out.append({k: d.get(k) for k in ("id", "kind", "title", "proposal", "saved", "by", "step")})
    return jsonify(sorted(out, key=lambda d: d.get("saved") or "", reverse=True))


@app.route("/api/drafts/<did>", methods=["GET"])
def api_draft_get(did):
    try:
        with open(_draft_path(did), encoding="utf-8") as f:
            return jsonify(json.load(f))
    except OSError:
        return jsonify(error="draft not found"), 404


@app.route("/api/drafts", methods=["POST"])
def api_draft_save():
    """save (or overwrite, same id) a wizard draft: {id?, kind, title, proposal, step, data}"""
    b = request.get_json(force=True) or {}
    if not b.get("kind") or not isinstance(b.get("data"), dict):
        return jsonify(error="kind and data are needed"), 400
    did = re.sub(r"[^A-Za-z0-9_-]", "", str(b.get("id") or "")) or f"DRAFT-{b['kind']}-{time.strftime('%y%m%d-%H%M%S')}"
    d = dict(id=did, kind=b["kind"], title=str(b.get("title") or "")[:200], proposal=str(b.get("proposal") or ""),
             step=b.get("step"), saved=time.strftime("%Y-%m-%d %H:%M"), by=session.get("name") or "", data=b["data"])
    os.makedirs(DRAFTS, exist_ok=True)
    with open(_draft_path(did), "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    return jsonify(id=did, saved=d["saved"])


@app.route("/api/drafts/<did>", methods=["DELETE"])
def api_draft_delete(did):
    try:
        os.remove(_draft_path(did))
        return jsonify(ok=True)
    except OSError:
        return jsonify(ok=False)


@app.route("/api/history")
def api_history():
    kinds = [k for k in (request.args.get("kinds") or "").split(",") if k]
    hist = [t for t in _load_history() if not kinds or t.get("kind") in kinds]
    for t in hist:
        t["files"] = [p for p in t.get("files") or [] if os.path.exists(p)]
    return jsonify(hist[:100])


PICK_CODE = r"""
import sys, tkinter as tk
from tkinter import filedialog
kind, initial = sys.argv[1], sys.argv[2]
root = tk.Tk(); root.withdraw(); root.attributes('-topmost', True); root.update()
if kind == 'folder':
    p = filedialog.askdirectory(parent=root, title='Choose folder', initialdir=initial or None)
elif kind == 'pdf':
    p = filedialog.askopenfilename(parent=root, title='Choose PDF', initialdir=initial or None, filetypes=[('PDF', '*.pdf'), ('All files', '*.*')])
else:
    p = filedialog.askopenfilename(parent=root, title='Choose Solid Edge assembly', initialdir=initial or None,
                                   filetypes=[('Solid Edge assembly', '*.asm'), ('Solid Edge part', '*.par *.psm'), ('All files', '*.*')])
print('PICK ' + (p or ''))
"""


@app.route("/api/pick", methods=["POST"])
def api_pick():
    """Open the Windows file / folder dialog on this PC and return the chosen path."""
    b = request.get_json(force=True)
    kind = b.get("kind", "asm")
    initial = b.get("initial") or ""
    if initial and os.path.isfile(initial):
        initial = os.path.dirname(initial)
    if not os.path.isdir(initial):
        initial = OUT_ROOT
    try:
        p = subprocess.run([sys.executable, "-I", "-c", PICK_CODE, kind, initial], capture_output=True, text=True, timeout=600)
        path = next((ln[5:].strip() for ln in p.stdout.splitlines() if ln.startswith("PICK ")), "")
        return jsonify(path=os.path.normpath(path) if path else "")
    except Exception as ex:
        return jsonify(error=str(ex)[:200]), 500


# ---------------------------------------------------------------- 2D drafting (team's ST-26 tools)


@app.route("/api/st26/status")
def api_st26_status():
    import st26_bridge as sb
    return jsonify(sb.status())


@app.route("/api/st26/recent")
def api_st26_recent():
    """Recently built assemblies (RO 3D builds) to draft, newest first."""
    import glob
    roots = [OUT_ROOT, os.path.join(os.path.dirname(OUT_ROOT), "T1")]
    found = []
    for r in roots:
        found += glob.glob(os.path.join(r, "*", "3D DESIGN", "*-000-00.asm"))
        found += glob.glob(os.path.join(r, "*", "*", "3D DESIGN", "*-000-00.asm"))
    found = sorted(set(found), key=lambda p: -os.path.getmtime(p))[:25]
    return jsonify([dict(path=p, name=os.path.basename(p), project=os.path.basename(os.path.dirname(os.path.dirname(p))),
                         date=time.strftime("%d-%m-%Y %H:%M", time.localtime(os.path.getmtime(p)))) for p in found])


@app.route("/api/st26/targets", methods=["POST"])
def api_st26_targets():
    import st26_bridge as sb
    body = request.get_json(force=True)
    try:
        return jsonify(sb.list_targets(body.get("asm", ""), body.get("kind", "subassemblies"), body.get("folder") or None))
    except Exception as ex:
        return jsonify(error=str(ex)[:300]), 500


ST26_PROCS = {}                 # job -> running ST Draft child, for Stop


@app.route("/api/st26/stop/<job>", methods=["POST"])
def api_st26_stop(job):
    p = ST26_PROCS.get(job)
    if p is None or p.poll() is not None:
        return jsonify(error="not running"), 404
    JOBS[job]["stopped"] = True
    JOBS[job]["log"].append("Stop requested…")
    p.terminate()
    return jsonify(ok=True)


def _st26_job(job, fn, kind="st26", title="", asm=None):
    log = JOBS[job]["log"]
    try:
        res = fn(log.append)
        for p in (res.get("pdfs") or []):
            SERVED_FILES.add(os.path.normcase(os.path.abspath(p)))
        JOBS[job].update(state="done", result=res)
        record_task(job, kind, title, res.get("pdfs") or [], asm=asm)
        log.append("done")
    except Exception as ex:
        ST26_PROCS.pop(job, None)
        if JOBS[job].get("stopped") and JOBS[job].get("kind") == "st26-draft":
            JOBS[job].update(state="stopped", result=dict(pdfs=[], stopped=True))
            log.append("Stopped by user.")
            return
        traceback.print_exc()
        JOBS[job].update(state="failed", error=str(ex)[:300])
        log.append("FAILED: " + str(ex)[:300])


@app.route("/api/st26/draft", methods=["POST"])
def api_st26_draft():
    import st26_bridge as sb
    b = request.get_json(force=True)
    asm, models = b.get("asm", ""), b.get("models") or []
    if asm and not os.path.isfile(asm):              # empty = folder list / the assembly open in Solid Edge (ST Draft)
        return jsonify(error="assembly not found"), 400
    if not models and not b.get("full_asm"):
        return jsonify(error="select at least one group / part or tick the full assembly"), 400
    out = b.get("out") or sb.default_path()          # ST Draft's fixed server folder (user's choice 02-11-2026)
    job = uuid.uuid4().hex[:8]
    JOBS[job] = dict(state="running", kind="st26-draft", log=[f"ST Draft: {len(models)} model(s) -> {out}"], result=None, error=None,
                     started=time.time(), step=None)

    def fn(say):
        res = sb.run_draft(asm, models, out, float(b.get("scale") or 0.5), bool(b.get("dims", True)), bool(b.get("bom", True)),
                           bool(b.get("full_asm")), bool(b.get("color")), on_line=say,
                           on_proc=lambda p: ST26_PROCS.__setitem__(job, p),
                           on_progress=lambda cur, total: JOBS[job].__setitem__("step", [max(cur, (JOBS[job].get("step") or [0])[0]), total]))
        ST26_PROCS.pop(job, None)
        return dict(items=res, pdfs=[r["pdf"] for r in res if r.get("pdf")], out=out, stopped=bool(JOBS[job].get("stopped")))
    title = f"ST Draft · {os.path.basename(asm) or 'folder list'} · {len(models)} model(s)" + (" + full asm" if b.get("full_asm") else "")
    threading.Thread(target=_st26_job, args=(job, fn, "st26-draft", title, asm), daemon=True).start()
    return jsonify(job=job)


@app.route("/api/st26/ga", methods=["POST"])
def api_st26_ga():
    import st26_bridge as sb
    b = request.get_json(force=True)
    asm = b.get("asm", "")
    if not os.path.isfile(asm):
        return jsonify(error="assembly not found"), 400
    levels = b.get("levels") or ["base"]
    job = uuid.uuid4().hex[:8]
    JOBS[job] = dict(state="running", kind="st26-ga", log=[f"GA plan levels: {', '.join(levels)}"], result=None, error=None, started=time.time())
    threading.Thread(target=_st26_job, args=(job, lambda say: sb.run_ga(asm, levels, b.get("flags") or {}, on_line=say), "st26-ga",
                                             f"GA plan · {os.path.basename(asm)} · {', '.join(levels)}", asm), daemon=True).start()
    return jsonify(job=job)


@app.route("/api/st26/launch", methods=["POST"])
def api_st26_launch():
    import st26_bridge as sb
    try:
        return jsonify(opened=sb.launch(request.get_json(force=True).get("tool")))
    except Exception as ex:
        return jsonify(error=str(ex)[:200]), 500


@app.route("/api/file")
def api_file():
    """Serve a PDF produced by a drafting job (only files the jobs reported)."""
    p = request.args.get("path", "")
    key = os.path.normcase(os.path.abspath(p))
    if key not in SERVED_FILES or not os.path.isfile(p):
        return jsonify(error="not available"), 404
    return send_file(p, mimetype="application/pdf", as_attachment=False, download_name=os.path.basename(p))


@app.route("/api/open-folder", methods=["POST"])
def api_open_folder():
    p = request.get_json(force=True).get("path", "")
    if p and os.path.isfile(p):
        p = os.path.dirname(p)
    if not p or not os.path.isdir(p):
        return jsonify(error="folder not found"), 404
    subprocess.Popen(["explorer", os.path.abspath(p)])
    return jsonify(ok=True)


@app.route("/api/open-file", methods=["POST"])
def api_open_file():
    """open a file a finished job produced (DWG in BricsCAD, XLSX in Excel, PDF ...) with its Windows program;
    only files listed in the task history, so the page cannot start anything else"""
    p = os.path.normcase(os.path.abspath(request.get_json(force=True).get("path", "") or ""))
    known = {os.path.normcase(os.path.abspath(f)) for t in _load_history() for f in (t.get("files") or [])}
    if p not in known or not os.path.isfile(p):
        return jsonify(error="file not found in the finished jobs"), 404
    os.startfile(p)
    return jsonify(ok=True)


@app.route("/api/build", methods=["POST"])
def api_build():
    body = request.get_json(force=True)
    if body.get("items"):
        design = apply_tree(body["design"], body["items"])
    else:
        design = apply_rows(body["design"], body.get("rows") or [])
    if isinstance(body.get("options"), dict):
        design["options"] = body["options"]          # layout options from the "3D options" panel
    job = uuid.uuid4().hex[:8]
    JOBS[job] = dict(state="running", kind="build", log=[], result=None, error=None, started=time.time())
    t = threading.Thread(target=run_build, args=(job, design, body.get("out") or OUT_ROOT, bool(body.get("draft", True)), body.get("layout") or "compact"), daemon=True)
    t.start()
    return jsonify(job=job)


# ---------------------------------------------------------------- 3D animation (se_animate, live in Solid Edge)


def run_anim(job, asm, mode="skid", kind=None, compose=None):
    """mode skid = our generated RO skid (se_animate); system / plant = WTT design assemblies (plant_animate)"""
    log = JOBS[job]["log"]
    try:
        import pythoncom
        import se_common as se
        pythoncom.CoInitialize()
        if not asm and not compose:
            doc = se.active_assembly()
            if doc is None:
                raise RuntimeError("no assembly open in Solid Edge - build one or choose a file")
            asm = str(doc.FullName)
        if mode == "system":
            import plant_animate
            res = plant_animate.animate_system(asm, kind or None, log=log.append)
        elif mode == "plant":
            import plant_animate
            if compose:
                asm = plant_animate.compose_plant(compose, log=log.append)
            res = plant_animate.animate_plant(asm, log=log.append)
        else:
            import se_animate
            log.append(f"animating {os.path.basename(asm)} in Solid Edge")
            res = se_animate.animate(asm, log=log.append)
        JOBS[job].update(state="done", result=res)
        what = {"system": "system animation", "plant": "plant animation"}.get(mode, "3D animation")
        record_task(job, "anim", f"{what} · {res['name']} · {round(res['frames'] / res['fps'])} s", [res.get("wmv")], asm=asm)
        log.append("done")
    except (Exception, SystemExit) as ex:
        traceback.print_exc()
        JOBS[job].update(state="failed", error=str(ex)[:300])
        log.append("FAILED: " + str(ex)[:300])
    finally:
        try:
            pythoncom.CoUninitialize()
        except Exception:
            pass


@app.route("/api/animate", methods=["POST"])
def api_animate():
    """Build-up + process animation. mode skid (default: the assembly open in Solid Edge), system {assembly, kind}
    or plant {assembly | compose: [system assemblies]}."""
    b = request.get_json(force=True)
    asm = (b.get("assembly") or "").strip()
    mode = b.get("mode") or "skid"
    compose = [p for p in (b.get("compose") or []) if p] if mode == "plant" else []
    for p in ([asm] if asm else []) + compose:
        if not (p.lower().endswith(".asm") and os.path.isfile(p)):
            return jsonify(error=f"assembly not found: {p}"), 400
    if mode in ("system", "plant") and not (asm or compose):
        return jsonify(error="choose an assembly"), 400
    busy = [j for j in JOBS.values() if j.get("state") == "running" and j.get("kind") in ("build", "anim")]
    if busy:
        return jsonify(error="Solid Edge is busy with another build / animation"), 409
    job = uuid.uuid4().hex[:8]
    JOBS[job] = dict(state="running", kind="anim", log=[], result=None, error=None, started=time.time())
    threading.Thread(target=run_anim, args=(job, asm, mode, b.get("kind"), compose), daemon=True).start()
    return jsonify(job=job)


@app.route("/api/systems")
def api_systems():
    """catalogue of WTT system / plant assemblies on X: (system_catalog.py)"""
    import system_catalog
    return jsonify(system_catalog.load())


@app.route("/api/systems/rescan", methods=["POST"])
def api_systems_rescan():
    if any(j.get("kind") == "scan" and j.get("state") == "running" for j in JOBS.values()):
        return jsonify(error="a scan of X: is already running"), 409
    job = uuid.uuid4().hex[:8]
    JOBS[job] = dict(state="running", kind="scan", log=[], result=None, error=None, started=time.time())

    def run():
        try:
            import system_catalog
            system_catalog.scan(log=JOBS[job]["log"].append)
            data = system_catalog.build(log=JOBS[job]["log"].append)
            JOBS[job].update(state="done", result=dict(generated=data["generated"]))
        except Exception as ex:
            JOBS[job].update(state="failed", error=str(ex)[:300])
    threading.Thread(target=run, daemon=True).start()
    return jsonify(job=job)


@app.route("/api/animate/frame/<job>/<int:n>")
def api_animate_frame(job, n):
    res = (JOBS.get(job) or {}).get("result") or {}
    p = os.path.join(res.get("frames_dir") or "", f"f{n:04d}.jpg")
    if not res.get("frames_dir") or not os.path.isfile(p):
        return jsonify(error="no such frame"), 404
    return send_file(p, mimetype="image/jpeg", max_age=3600)


@app.route("/api/animate/video/<job>")
def api_animate_video(job):
    res = (JOBS.get(job) or {}).get("result") or {}
    p = res.get("wmv")
    if not p or not os.path.isfile(p):
        return jsonify(error="no video"), 404
    return send_file(p, mimetype="video/x-ms-wmv", as_attachment=True, download_name=os.path.basename(p))


@app.route("/api/status/<job>")
def api_status(job):
    j = JOBS.get(job)
    if not j:
        return jsonify(state="unknown", log=[], error="no such job")
    return jsonify(state=j["state"], step=j.get("step"), log=j["log"], result=j["result"], error=j["error"],
                   elapsed=round(time.time() - j.get("started", time.time()), 1))


if __name__ == "__main__":
    port = int(os.environ.get("WTT_UI_PORT", "8765"))
    print(f"WTT RO 3D Designer UI: http://localhost:{port}/app  (http://127.0.0.1:{port}/app)")
    # local only: this PC drives Solid Edge, so the UI is for the person at this desk.
    # Chrome resolves "localhost" to the IPv6 loopback first, so listen on ::1 as well as 127.0.0.1.
    # waitress (production WSGI server): the Flask dev server stalled its accept loop during long jobs.
    try:
        from waitress import serve
        print(" * waitress on 127.0.0.1 and [::1]")
        serve(app, listen=f"127.0.0.1:{port} [::1]:{port}", threads=16, channel_timeout=600, connection_limit=200)
        raise SystemExit(0)
    except ImportError:
        pass
    from werkzeug.serving import make_server
    try:
        v6 = make_server("::1", port, app, threaded=True)
        threading.Thread(target=v6.serve_forever, daemon=True).start()
    except Exception as ex:
        print("IPv6 loopback not available:", ex)
    app.run(host="127.0.0.1", port=port, debug=False, threaded=True)
