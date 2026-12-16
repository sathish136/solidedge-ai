"""Read an RO projection sheet (Hydranautics IMSDesign PDF, as used by WTT process team)
and turn it into the design JSON that se_build.py / make_mr.py consume.

Usage:
    python -I parse_projection.py "<projection>.pdf" --out design.json [--project WTT-1234] [--client "..."] [--kld 100]

Extracted: permeate / raw water flow per train, recovery, HP pump flow and feed pressure,
temperature, pH, average flux, membrane age, feed type, the stage table (permeate, feed,
concentrate flow, flux, membrane type, element quantity, PV x elements), chemical dose,
stream table.  Everything else (vessels PSI rating, pipes, pumps, skid) is derived with
the same rules as ro_sizing.py, so the projection drives the 3D build.
"""
import argparse
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ro_sizing as rs  # noqa: E402


def pdf_text(path):
    try:
        from pypdf import PdfReader
    except ImportError:
        sys.exit("pip install pypdf")
    rd = PdfReader(path)
    return "\n".join((p.extract_text() or "") for p in rd.pages)


NUM = r"(-?\d+(?:\.\d+)?)"


def grab(text, label, unit=None):
    # labels and values may be separated by other column text in two-column IMSDesign layouts
    pat = re.escape(label).replace(r"\ ", r"\s+") + r"[^\d\n-]{0,40}?" + NUM + (r"\s*" + re.escape(unit) if unit else "")
    m = re.search(pat, text, re.IGNORECASE)
    return float(m.group(1)) if m else None


def parse(text):
    p = {}
    p["permeate_m3h"] = grab(text, "Permeate flow/train", "m3/h")
    p["raw_water_m3h"] = grab(text, "Raw water flow/train", "m3/h")
    p["recovery_pct"] = grab(text, "Permeate recovery", "%")
    p["system_recovery_pct"] = grab(text, "Total system recovery", "%")
    p["hpp_flow_m3h"] = grab(text, "HP pump flow", "m3/h")
    p["feed_pressure_bar"] = grab(text, "Feed pressure", "bar")
    p["feed_temp_c"] = grab(text, "Feed temperature")
    p["concentrate_recirculation_m3h"] = grab(text, "Concentrate Circulation", "m3/h")
    p["feed_ph"] = grab(text, "Feed Water pH")
    p["avg_flux_lmh"] = grab(text, "Average flux", "lmh")
    p["membrane_age_years"] = grab(text, "Membrane age")
    p["fouling_factor"] = grab(text, "Fouling factor")
    p["ndp_bar"] = grab(text, "Pass NDP", "bar")
    p["specific_energy_kwh_m3"] = grab(text, "Pumping specific energy", "kWh/m3")
    m = re.search(r"Feed type\s+([A-Za-z \-]+?)\s*(?:Pretreatment|\n)", text)
    p["feed_type_text"] = m.group(1).strip() if m else ""
    m = re.search(r"Project name\s+(\S+)", text)
    p["project_name"] = m.group(1) if m else ""
    m = re.search(r"Client Name\s+(\S+)", text)
    p["client_name"] = m.group(1) if m else ""
    m = re.search(r"Chemical dose, mg/l, (\d+) %\s+" + NUM + r"\s+(\w+)", text)
    p["dose"] = dict(conc_pct=float(m.group(1)), mg_l=float(m.group(2)), chemical=m.group(3)) if m else None
    # stage table rows: "1-1 2.8 8.0 5.2 25.0 0.3 26.3 1.15 0.0 0 11.7 31.1 CPA5-LD 3 1 x 3M"
    # the summary table repeats on every page: keep the first occurrence of each pass-stage.
    # "Flow / Vessel  Feed  Conc" are PER-VESSEL flows in IMSDesign; stage totals = per vessel x vessels.
    stages = []
    seen = set()
    for m in re.finditer(r"^(\d)-(\d)\s+" + NUM + r"\s+" + NUM + r"\s+" + NUM + r"\s+" + NUM + r"\s+" + NUM + r"\s+" + NUM + r"\s+" + NUM
                         + r"(?:\s+" + NUM + r")+?\s+([A-Z][A-Z0-9\-]+)\s+(\d+)\s+(\d+)\s*x\s*(\d+)M", text, re.MULTILINE):
        key = (int(m.group(1)), int(m.group(2)))
        if key in seen:
            continue
        seen.add(key)
        vessels = int(m.group(13))
        stages.append(dict(pass_no=key[0], stage=key[1], permeate_m3h=float(m.group(3)),
                           feed_per_vessel_m3h=float(m.group(4)), conc_per_vessel_m3h=float(m.group(5)),
                           feed_m3h=round(float(m.group(4)) * vessels, 2), concentrate_m3h=round(float(m.group(5)) * vessels, 2),
                           flux_lmh=float(m.group(6)), dp_bar=float(m.group(7)), flux_max_lmh=float(m.group(8)),
                           beta=float(m.group(9)), membrane=m.group(11), elements=int(m.group(12)), vessels=vessels, elems_per_vessel=int(m.group(14))))
    # stage-wise pressure columns are variable; pull "Conc" pressure per stage from the detail table if present
    pressures = {}
    for m in re.finditer(r"^(\d)-(\d)\s+(\d)\s+" + NUM + r"\s+" + NUM + r"\s+" + NUM + r"\s+" + NUM, text, re.MULTILINE):
        key = int(m.group(2))
        pressures.setdefault(key, float(m.group(4)))   # feed pressure at element 1 of the stage
    for s in stages:
        s["feed_pressure_bar"] = pressures.get(s["stage"])
    p["stages"] = stages
    # stream table
    streams = []
    for m in re.finditer(r"^(\d{1,2})\s+" + NUM + r"\s+" + NUM + r"\s+" + NUM + r"\s+" + NUM + r"\s+" + NUM + r"\s*$", text, re.MULTILINE):
        streams.append(dict(no=int(m.group(1)), flow_m3h=float(m.group(2)), pressure_bar=float(m.group(3)), tds=float(m.group(4)), ph=float(m.group(5)), cond=float(m.group(6))))
    p["streams"] = streams
    m = re.search(r"TDS\s+" + NUM + r"\s+" + NUM, text)
    p["feed_tds_ppm"] = float(m.group(1)) if m else None
    return p


def feed_type_from_text(t):
    t = (t or "").lower()
    if "waste" in t or "industrial" in t:
        return "industrial"
    if "sea" in t:
        return "reject"
    if "surface" in t or "river" in t:
        return "raw"
    return "brackish"


def to_design(p, kld=None, project=None, client=None, hours=None):
    """Design JSON from the projection, reusing ro_sizing for pumps, lines and skid."""
    perm = p["permeate_m3h"] or 0.0
    if not perm and p["stages"]:
        perm = round(sum(s["permeate_m3h"] for s in p["stages"]), 2)
    if not perm and p["raw_water_m3h"] and (p["recovery_pct"] or p["system_recovery_pct"]):
        perm = round(p["raw_water_m3h"] * (p["system_recovery_pct"] or p["recovery_pct"]) / 100.0, 2)
    if not perm and kld and hours:
        perm = kld / hours
    if not perm:
        raise SystemExit("could not read permeate flow from the sheet; pass --kld")
    p["permeate_m3h"] = perm
    if not p["raw_water_m3h"] and p["stages"]:
        p["raw_water_m3h"] = p["stages"][0]["feed_m3h"]
    hours = hours or (20 if perm <= 6 else 24)
    kld = kld or round(perm * hours)
    feed_type = feed_type_from_text(p["feed_type_text"])
    inputs = dict(kld=kld, hours=hours, feed=feed_type, tds=p["feed_tds_ppm"] or 2000,
                  recovery=p["system_recovery_pct"] or p["recovery_pct"], project=project, client=client)
    if project:
        inputs["project"] = project
    d = rs.design({k: v for k, v in inputs.items() if v is not None})
    # overwrite the process basis and array with the projection's numbers
    d["process"].update(permeate_m3h=perm, feed_m3h=p["raw_water_m3h"] or d["process"]["feed_m3h"],
                        reject_m3h=round((p["raw_water_m3h"] or 0) - perm, 2) if p["raw_water_m3h"] else d["process"]["reject_m3h"],
                        recovery_pct=p["system_recovery_pct"] or p["recovery_pct"] or d["process"]["recovery_pct"],
                        flux_lmh=p["avg_flux_lmh"] or d["process"]["flux_lmh"], hpp_flow_m3h=p["hpp_flow_m3h"] or d["process"]["hpp_flow_m3h"],
                        hpp_pressure_bar=p["feed_pressure_bar"] or d["process"]["hpp_pressure_bar"], feed_tds_ppm=p["feed_tds_ppm"] or d["process"]["feed_tds_ppm"],
                        feed_temp_c=p["feed_temp_c"], feed_ph=p["feed_ph"], concentrate_recirculation_m3h=p["concentrate_recirculation_m3h"],
                        projection=dict(project=p["project_name"], client=p["client_name"], feed_type=p["feed_type_text"], membrane_age=p["membrane_age_years"],
                                        fouling_factor=p["fouling_factor"], ndp_bar=p["ndp_bar"], specific_energy=p["specific_energy_kwh_m3"], dose=p["dose"]))
    if p["stages"]:
        size_in = 4 if "4040" in (p["stages"][0]["membrane"] + "") or perm <= 1.5 else 8
        total_elements = sum(s["elements"] for s in p["stages"])
        # WTT Mini RO practice: a short projection vessel (1 x 3M) is built as 3 single-element vessels in parallel
        mini_style = total_elements <= 8 and all(s["elems_per_vessel"] <= 3 for s in p["stages"])
        array = []
        for i, s in enumerate(p["stages"]):
            fp = s.get("feed_pressure_bar") or (p["feed_pressure_bar"] or 12)
            psi = 300 if fp <= 17 else (450 if fp <= 27 else (600 if fp <= 38 else (1000 if fp <= 65 else 1500)))
            epv = s["elems_per_vessel"]
            if mini_style:
                s = dict(s, vessels=s["elements"], elems_per_vessel=1, feed_m3h=s["feed_per_vessel_m3h"], concentrate_m3h=s["conc_per_vessel_m3h"])
                epv = 1
            part = (rs.MINI_RO[100]["ref"] and "DHIVAKAR\\MINI RO-00\\RO-100-KLD\\3D DESIGN\\PV_300PSI_2D6D_1E.par") if (epv == 1 and size_in == 8) else \
                   ("DHIVAKAR\\MINI RO-00\\RO-20-KLD\\RO_END_Port _01.par" if (epv == 1 and size_in == 4) else
                    (f"SE LIBRARIES\\RO PRESSURE VESSEL\\PROTEC\\{psi} PSI\\PROTEC_PV_{psi}PSI_STDPORT_6E.par" if epv == 6 else f"PLACEHOLDER:{size_in}IN:{epv}E:{psi}PSI"))
            array.append(dict(stage=s["stage"], vessels=s["vessels"], elems_per_vessel=epv, psi=psi, feed_m3h=s["feed_m3h"], permeate_m3h=s["permeate_m3h"],
                              concentrate_m3h=s["concentrate_m3h"], feed_per_vessel_m3h=round(s["feed_m3h"] / max(1, s["vessels"]), 2), flux_lmh=s["flux_lmh"],
                              feed_pressure_bar=fp, membrane=s["membrane"], port="side port", port_dn="DN40" if size_in == 8 else "DN25", booster_pump=(i > 0 and fp > 18),
                              vessel_part=part))
        d["array"] = array
        d["membranes"] = dict(model=p["stages"][0]["membrane"], size_in=size_in, elements=sum(s["elements"] for s in p["stages"]),
                              area_m2=rs.MEMBRANES[size_in]["area_m2"], vessels=sum(s["vessels"] for s in p["stages"]))
    d["source"] = dict(projection_pdf=True, hours_per_day=hours)
    d["title"] = f"{d['project']} RO {int(round(kld))} KLD" + (f" - {client}" if client else (f" - {p['client_name']}" if p['client_name'] else ""))
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("--out")
    ap.add_argument("--project")
    ap.add_argument("--client")
    ap.add_argument("--kld", type=float)
    ap.add_argument("--hours", type=float)
    a = ap.parse_args()
    text = pdf_text(a.pdf)
    p = parse(text)
    d = to_design(p, kld=a.kld, project=a.project, client=a.client, hours=a.hours)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=2)
        print(f"design written: {a.out}")
    print(json.dumps({k: v for k, v in p.items() if k not in ("streams",)}, indent=1)[:2500])
    print()
    print(rs.summary(d))


if __name__ == "__main__":
    main()
