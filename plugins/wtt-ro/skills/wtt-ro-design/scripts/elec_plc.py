"""PLC I/O, instrument communication, panel size and panel BOM of a WTT panel (Electrical module, step "Panels & PLC").

Built on the starter calculation (elec_starter.calc_panel) and WTT's own procurement (ERPNext purchase orders 2026):
  * PLC families as bought: Beckhoff (C6015 IPC + EK1100 EtherCAT coupler per panel + EL cards: EL1809 16DI / EL1008 8DI,
    EL2809 16DO / EL2008 8DO, EL3058 8AI / EL3054 4AI, EL4024 4AO / EL4022 2AO, EL6021 RS485, EL3403 power measurement,
    EL9410 power feed, EL9011 end cap, TF6250 Modbus TCP licence), Siemens S7-1200 (CPU1214C + DI16 / DO16 +
    CB1241 RS485 + 7" HMI, small jobs), Inovance Easy (Mini RO set).
  * enclosures: RAL7035 floor mount 600 / 800 / 1000 / 1200 x 1800 / 2000 x 500 / 600 with side panels, wall mount
    400x500x210 ... 800x1200x300; RSV Automation makes most of them (Rittal sometimes).
  * HART -> Modbus TCP converters and RS485 -> Modbus TCP converters for instrument communication.

I/O rules (WTT-0871 Guetermann 2026 EPLAN set, PLC INPUTS / OUTPUTS pages): per motor feeder DI RUNNING (-K 13/14, drive
run relay) and HEALTHY (MPCB -Q 43/44, submersibles + thermistor relay -R2n 11/14, OLR 97/98 on MCB feeders, drive fault
relay); DO "<motor> ON" through a slim relay -SR (24 V DC coil on the card, its 11/14 contact in the 230 V AC control
circuit switches the contactor coil / drive run input); VFD also AI FREQ FB + AO FREQ REF.  Instruments: transmitters /
analysers / flow meters 4-20 mA AI (or a Modbus RTU / HART node), level floats and switches DI, actuated valves DO OPEN +
DI OPEN FB + DI CLOSE FB, gauges local.  Panel: DI CONTROL ON (-K0 53/54), ACKNOWLEDGEMENT (-S2), RESET (-S3); DO HOOTER
(-SR -> -H11).  Spare channels: 20 % by default.

Panel size: the mounting plate is packed shelf by shelf (incomer + CTs + energy meter + control transformer + control MCBs,
PLC + SMPS + slim relays, feeder columns MPCB over contactor, drives, terminals) with 40 mm wiring ducts, side ducts and a
bottom cable-entry zone; the smallest enclosure (WTT ERP sizes, then multi-section line-ups) whose plate, door and depth
fit is taken.
"""
import math
import re

# ------------------------------------------------------------------------------------------------ PLC families
# card: (code, erp item name, kind, channels, width mm)
BECKHOFF = dict(
    key="beckhoff", name="Beckhoff C6015 + EtherCAT (WTT standard)",
    cpu=("C6015", "PLCCPU-PLCCPU-BO-IPC-C6015-0010/00002579-DESC-4GB-24VDC-IP 20", "CPU", 0, 82),
    coupler=("EK1100", "PLC REMOTE CPU-PLC - CPU-BO-EK1100-24VDC-ECAT-UPTO 100 MTR-UPTO 65534-NIL-NIL", "COUPLER", 0, 44),
    cards=dict(
        DI=[("EL1809", "PLC - IO MODULES-PLC - IO CARDS-BO-DI-24 3S-EL 1809-16 DI-NIL-1W-24VDC-NIL-NIL-NIL", "DI", 16, 12),
            ("EL1008", "PLC - IO MODULES-PLC - IO CARDS-BO-DI-24 3S-EL 1008-8 DI-NIL-1W-24VDC-NIL-NIL-NIL", "DI", 8, 12)],
        DO=[("EL2809", "PLC - IO MODULES-PLC - IO CARDS-BO-DO- 0.5 A-EL 2809-16 DO-NIL-1W-24VDC-NIL-NIL-NIL", "DO", 16, 12),
            ("EL2008", "PLC - IO MODULES-PLC - IO CARDS-BO-DO- 0.5 A-EL 2008-8 DO-NIL-1W-24VDC-NIL-NIL-NIL", "DO", 8, 12)],
        AI=[("EL3058", "PLC - IO MODULES-PLC - IO CARDS-BO-AI-4-20MA-EL 3058-8AI-SE-1W-24VDC-12B-NIL-NIL", "AI", 8, 12),
            ("EL3054", "PLC - IO MODULES-PLC - IO CARDS-BO-AI-4-20MA-EL 3054-4AI-SE-1W-24V-12B-NIL-NIL", "AI", 4, 12)],
        AO=[("EL4024", "PLC - IO MODULES-PLC - IO CARDS-BO-AO-4-20MA-EL 4024-4AQ-SE-1W-24VDC-12B-NIL-NIL", "AO", 4, 12),
            ("EL4022", "PLC - IO MODULES-PLC - IO CARDS-BO-AO-4-20MA-EL 4022-2AQ-SE-3 WIRE-24VDC-12B-NIL-NIL", "AO", 2, 12)]),
    rs485=("EL6021", "PLC - ACCESSORIES-PLC-ACS-BO-CM-RS422/RS485 COMMUNICATION INTERFACE-EL6021-24VDC-OWS-RS422/RS485", "COMM", 1, 12),
    power=("EL3403", "PLC - ACCESSORIES-PLC-ACS-BO-PMC-MPP-EL3403-0010-24VDC-NIL-NIL-NIL-NIL", "PM", 1, 12),
    feed=("EL9410", "PLC - ACCESSORIES-PLC-ACS-BO-PSM-PST-EL 9410-IN 24 VDC, OUT 5V/ 2A-NIL-NIL-NIL-NIL", "FEED", 0, 12),
    end=("EL9011", "PLC - ACCESSORIES-PLC-ACS-BO-SBE-BEC-EL 9011-NIL-NIL-NIL-NIL-NIL", "END", 0, 12),
    licences=[("TF6250", "PLCLICENSE-PLCLICENCE-BO-TC3 MODBUS TCP LICENSE-NIL-TF6250-0240"),
              ("TF6255", "TF6255 | TwinCAT 3 Modbus RTU"),
              ("TF2000", "TF2000-0250-License for usage of TwinCAT 3 HMI Server")],
    remote=True, onboard={}, max_cards=60, cpu_24v=1.2, card_24v=0.05,
    bus="EtherCAT")
SIEMENS = dict(
    key="siemens", name="Siemens S7-1200 (CPU 1214C)",
    cpu=("CPU1214C", "PLC-SIE-S71200-CPU1214C", "CPU", 0, 110),
    coupler=None,
    cards=dict(
        DI=[("SM1221 DI16", "PLC-SIE-S71200-DI16", "DI", 16, 45), ("SM1221 DI8", "PLC-SIE-S71200-DI8", "DI", 8, 45)],
        DO=[("SM1222 DO16", "PLC-SIE-S71200-DO16", "DO", 16, 45), ("SM1222 DO8", "PLC-SIE-S71200-DO8", "DO", 8, 45)],
        AI=[("SM1231 AI8", "PLC-SIE-S71200-AI8", "AI", 8, 45), ("SM1231 AI4", "PLC-SIE-S71200-AI4", "AI", 4, 45)],
        AO=[("SM1232 AO4", "PLC-SIE-S71200-AO4", "AO", 4, 45), ("SM1232 AO2", "PLC-SIE-S71200-AO2", "AO", 2, 45)]),
    rs485=("CB1241", "PLC-SIE-S71200-CB1241-RS485", "COMM", 1, 0),
    power=None, feed=None, end=None, licences=[],
    remote=False, onboard=dict(DI=14, DO=10, AI=2, AO=0), max_cards=8, cpu_24v=0.5, card_24v=0.06,
    bus="PROFINET")
INOVANCE = dict(
    key="inovance", name="Inovance Easy (Mini RO)",
    cpu=("Easy301-0808TN", "Easy301-0808TN-INT", "CPU", 0, 70),
    coupler=None,
    cards=dict(
        DI=[("GL20-1600END", "GL20-1600END-INT", "DI", 16, 25)],
        DO=[("GL20-0016ETN", "GL20-0016ETN-INT", "DO", 16, 25)],
        AI=[("GL20-4AD", "GL20-4AD-INT", "AI", 4, 25)],
        AO=[("GL20-4DA", "GL20-4DA", "AO", 4, 25)]),
    rs485=None, power=None, feed=None, end=None, licences=[],
    remote=False, onboard=dict(DI=8, DO=8, AI=0, AO=0), max_cards=16, cpu_24v=0.4, card_24v=0.05,
    bus="Ethernet")
SIEMENS_1215 = dict(SIEMENS, key="s7-1215", name="Siemens S7-1200 (CPU 1215C)",
                    cpu=("CPU1215C", "PLC-SIE-S71200-CPU1215C", "CPU", 0, 130), onboard=dict(DI=14, DO=10, AI=2, AO=2))
# S7-1500 + ET200SP as bought for WTT-0528 (CPU 1515-2 PN, ET200SP modules on base units A0 / B0)
ET200SP = dict(
    key="s7-1500", name="Siemens S7-1500 (CPU 1515-2 PN) + ET200SP",
    cpu=("CPU1515-2PN", "PLC-CPU-1515-2PN-6ES7515-2AN03-0AB0", "CPU", 0, 70),
    coupler=("IM155-6PN", "PLC-SIE-ET2SP-IM155-6PN-HF", "COUPLER", 0, 50),
    cards=dict(
        DI=[("ET200SP DI16", "Siemens ET200SP Digital Input Module 16DI 24VDC", "DI", 16, 15),
            ("ET200SP DI8", "Siemens ET200SP Digital Input Module 8DI 24VDC", "DI", 8, 15)],
        DO=[("ET200SP DQ16", "Siemens ET200SP Digital Output Module 16DQ 24VDC 0.5A", "DO", 16, 15),
            ("ET200SP DQ8", "Siemens ET200SP Digital Output Module 8DQ 24VDC 0.5A", "DO", 8, 15)],
        AI=[("ET200SP AI8", "Siemens ET200SP Analog Input Module 8AI U/I", "AI", 8, 15),
            ("ET200SP AI4", "Siemens ET200SP Analog Input Module 4AI U/I", "AI", 4, 15)],
        AO=[("ET200SP AO4", "Siemens ET200SP Analog Output Module 4AO U/I", "AO", 4, 15),
            ("ET200SP AO2", "Siemens ET200SP Analog Output Module 2AO U/I", "AO", 2, 15)]),
    rs485=("ET200SP CM PtP", "Siemens ET200SP CM PtP RS485 Modbus RTU", "COMM", 1, 15),
    power=None, feed=None, end=("ET200SP SERVER", "Siemens ET200SP Server Module (included with IM)", "END", 0, 15),
    base=[("BU A0", "PLC-Base Unit A0 Siemens ET200SP"), ("BU B0", "PLC-Base Unit B0 Siemens ET200SP")],
    licences=[], remote=True, onboard={}, max_cards=64, cpu_24v=1.0, card_24v=0.04, bus="PROFINET")
FAMILIES = {f["key"]: f for f in (BECKHOFF, SIEMENS, SIEMENS_1215, ET200SP, INOVANCE)}
MAKE_OF = {"beckhoff": "BECKHOFF", "siemens": "SIEMENS", "s7-1215": "SIEMENS", "s7-1500": "SIEMENS", "inovance": "INOVANCE"}

HMI = {"none": None,
       "7": ("HMI 7\"", "HMI7INCH800X480TFTSMN6AV2123-3GB32-0AW0", (214, 158)),
       "10": ("HMI 10\"", "HMI 10INCH 1280X800 TFT PROFINET/ETHERNET", (274, 190)),
       "scada": ("SCADA PC", "SCADA PC WITH 24\" MONITOR (CONTROL ROOM)", None)}
HART_CONV = "HARTTOMODBUSTCPCONVERTER-HMC-AM-SUPPLIER TO SPECIFY"
RTU_CONV = "RS485 Modbus RTU to Ethernet Modbus TCP/IP Converter"
SWITCH = "PLC-Network Switch TSW030"
ROUTER = "PLC-Network 5G Router Teltonika RUTM31-5G"

# ------------------------------------------------------------------------------------------------ instruments
# kind -> (signal, description, default range / note)
INSTR = {
    "LT": ("AI", "LEVEL TRANSMITTER", "0-5 m"),
    "PT": ("AI", "PRESSURE TRANSMITTER", "0-10 bar"),
    "DPT": ("AI", "DIFFERENTIAL PRESSURE TRANSMITTER", "0-2.5 bar"),
    "EMFM": ("AI", "ELECTROMAGNETIC FLOW METER", "0-50 m3/hr"),
    "FT": ("AI", "FLOW TRANSMITTER", "0-50 m3/hr"),
    "pH": ("AI", "pH ANALYSER", "0-14 pH"),
    "ORP": ("AI", "ORP ANALYSER", "-1000-1000 mV"),
    "DO": ("AI", "DISSOLVED OXYGEN ANALYSER", "0-20 mg/l"),
    "COND": ("AI", "CONDUCTIVITY ANALYSER", "0-5000 uS/cm"),
    "TDS": ("AI", "TDS ANALYSER", "0-2000 ppm"),
    "TURB": ("AI", "TURBIDITY ANALYSER", "0-100 NTU"),
    "TT": ("AI", "TEMPERATURE TRANSMITTER", "0-100 degC"),
    "MLSS": ("AI", "MLSS ANALYSER", "0-20000 mg/l"),
    "LF": ("DI", "LEVEL FLOAT SWITCH", "LOW / HIGH"),
    "LS": ("DI", "LEVEL SWITCH", "LOW / HIGH"),
    "PS": ("DI", "PRESSURE SWITCH", "-"),
    "FS": ("DI", "FLOW SWITCH", "-"),
    "SV": ("VALVE", "ACTUATED VALVE", "OPEN / CLOSE"),
    "PI": ("LOCAL", "PRESSURE GAUGE", "LOCAL"),
}
SIGNALS = ("4-20mA", "MODBUS", "HART", "DI", "VALVE", "LOCAL")
_KIND_WORDS = [("DIFFERENTIAL PRESSURE", "DPT"), ("PRESSURE TRANSMITTER", "PT"), ("PRESSURE GAUGE", "PI"),
               ("PRESSURE SWITCH", "PS"), ("LEVEL TRANSMITTER", "LT"), ("LEVEL FLOAT", "LF"), ("LEVEL SWITCH", "LS"),
               ("FLOW METER", "EMFM"), ("FLOWMETER", "EMFM"), ("ROTAMETER", "PI"), ("FLOW SWITCH", "FS"),
               ("FLOW TRANSMITTER", "FT"), ("PH", "pH"), ("ORP", "ORP"), ("DISSOLVED OXYGEN", "DO"), ("DO SENSOR", "DO"),
               ("DO ANALY", "DO"), ("CONDUCTIVITY", "COND"), ("TDS", "TDS"), ("TURBIDITY", "TURB"), ("MLSS", "MLSS"),
               ("TEMPERATURE", "TT"), ("SOLENOID VALVE", "SV"), ("ACTUATED", "SV"), ("PNEUMATIC", "SV"),
               ("MOTORISED VALVE", "SV"), ("MOTORIZED VALVE", "SV")]


def kind_of(desc, tag=""):
    d = f" {str(desc or '').upper()} "
    t = str(tag or "").upper()
    for w, k in _KIND_WORDS:
        if w == "PH":
            if re.search(r"\bPH\b", d):
                return k
        elif w in d:
            return k
    m = re.match(r"([A-Z]+)", t)
    if m and m.group(1) in INSTR:
        return m.group(1)
    if t.startswith("PH"):
        return "pH"
    return None


def default_signal(kind):
    s = INSTR.get(kind, ("AI",))[0]
    return {"AI": "4-20mA", "DI": "DI", "VALVE": "VALVE", "LOCAL": "LOCAL"}[s]


def expand_tags(tag, qty):
    """'LT-901 to 903' / qty 3 -> ['LT-901', 'LT-902', 'LT-903']"""
    tag = str(tag or "").strip()
    n = max(0, int(float(qty or 0)))
    m = re.match(r"^([A-Za-z]+)-(\d+)(?:\s*to\s*(\d+))?$", tag)
    if not m:
        return [tag if n <= 1 else f"{tag}-{i + 1}" for i in range(n)] if tag else [f"I{i + 1}" for i in range(n)]
    pre, a = m.group(1), int(m.group(2))
    return [f"{pre}-{a + i}" for i in range(n)]


# ------------------------------------------------------------------------------------------------ I/O list
def _sig(io, tag, desc, src, dev=None, kind=None, rng=None, sys=None):
    return dict(io=io, tag=tag, desc=desc, src=src, dev=dev, kind=kind, rng=rng, system=sys)


def io_list(panel, opts=None):
    """panel = calc_panel output + instruments[] + settings -> signals [{io, tag, desc, src, dev, kind}] and
    communication nodes [{tag, desc, proto}]"""
    opts = opts or {}
    vfd_comm = (opts.get("vfd_control") or "hardwired") == "modbus"
    import elec_vfd as _ev
    vmk = panel.get("vfd_make") or opts.get("vfd_make")
    sig, nodes = [], []
    for f in panel.get("feeders") or []:
        n, tag = f["no"], f.get("tag") or f"M{f['no']}"
        name = f.get("desc") or tag
        st = f.get("starter")
        healthy = f"-Q{n} {f.get('aux') or '43/44'}"           # MPCB aux (OLR 97/98 on an MCB / MCCB feeder)
        if f.get("thermistor") and st != "VFD":
            healthy = f"-R2{n} 11/14"                           # thermistor relay of a submersible, in series with the MPCB aux
        if st == "VFD" and vfd_comm:
            nodes.append(dict(tag=f"-U{n}", desc=f"{name} VFD", proto="MODBUS RTU", feeder=n))
            sig.append(_sig("DI", tag, f"{name} RUNNING", "drive", _ev.dev(vmk, n, "running"), "motor"))
            sig.append(_sig("DI", tag, f"{name} HEALTHY", "drive", _ev.dev(vmk, n, "healthy"), "motor"))
            sig.append(_sig("DO", tag, f"{name} ON", "sr", f"-SR{n}", "motor"))
            continue
        if st in ("VFD", "SOFT"):
            sig.append(_sig("DI", tag, f"{name} RUNNING", "drive", _ev.dev(vmk, n, "running") if st == "VFD" else f"-U{n} 13/14", "motor"))
            sig.append(_sig("DI", tag, f"{name} HEALTHY", "drive", _ev.dev(vmk, n, "healthy") if st == "VFD" else f"-U{n} 95/96", "motor"))
        else:
            sig.append(_sig("DI", tag, f"{name} RUNNING", "aux", f"-K{n}{'M' if st == 'SD' else ''} 13/14", "motor"))
            sig.append(_sig("DI", tag, f"{name} HEALTHY", "olr" if f.get("sw") in ("MCB", "MCCB") else "mpcb", healthy, "motor"))
        if not f.get("local_sel"):                              # agitators run from a door selector switch (WTT-0871 -S5 / -S6)
            sig.append(_sig("DO", tag, f"{name} ON", "sr", f"-SR{n}", "motor"))
        if st == "VFD":
            sig.append(_sig("AI", tag, f"{name} FREQ FB", "drive", _ev.dev(vmk, n, "fb"), "motor", "0-50 Hz"))
            sig.append(_sig("AO", tag, f"{name} FREQ REF", "drive", _ev.dev(vmk, n, "ref"), "motor", "0-50 Hz"))
    for ins in panel.get("instruments") or []:
        kind = ins.get("kind") or kind_of(ins.get("desc"), ins.get("tag"))
        s = ins.get("signal") or default_signal(kind)
        if s == "LOCAL":
            continue
        desc = ins.get("desc") or INSTR.get(kind, ("", "INSTRUMENT"))[1]
        rng = ins.get("range") or INSTR.get(kind, ("", "", ""))[2]
        for t in expand_tags(ins.get("tag"), ins.get("qty") or 1):
            if s == "4-20mA":
                sig.append(_sig("AI", t, f"{t} {desc}", "field", t, kind, rng, ins.get("system")))
            elif s in ("MODBUS", "HART"):
                nodes.append(dict(tag=t, desc=desc, proto="MODBUS RTU" if s == "MODBUS" else "HART", kind=kind,
                                  system=ins.get("system")))
            elif s == "DI":
                sig.append(_sig("DI", t, f"{t} {desc}", "field", t, kind, rng, ins.get("system")))
            elif s == "VALVE":
                sig.append(_sig("DO", t, f"{t} OPEN", "valve", t, kind, None, ins.get("system")))
                sig.append(_sig("DI", t, f"{t} OPEN FB", "field", f"{t} ZSO", kind, None, ins.get("system")))
                sig.append(_sig("DI", t, f"{t} CLOSE FB", "field", f"{t} ZSC", kind, None, ins.get("system")))
    if not is_jb(panel):                                       # a junction box has no door devices / hooter
        for io, desc, dev in (("DI", "CONTROL ON", "-K0 53/54"), ("DI", "ACKNOWLEDGEMENT", "-S2 3/4"), ("DI", "RESET", "-S3 3/4"),
                              ("DO", "HOOTER", "-SRH")):
            sig.append(_sig(io, panel.get("short") or "PNL", desc, "sr" if io == "DO" else "panel", dev, "panel"))
    return sig, nodes


def _cont_a(f):
    m = re.search(r"(\d+)", str(f.get("contactor") or ""))
    return int(m.group(1)) if m else 9


# ------------------------------------------------------------------------------------------------ cards
def _cards_for(fam, io, need):
    """cards of one kind for `need` channels: biggest card for the bulk, the small card for a small remainder"""
    opts = fam["cards"].get(io) or []
    if not opts or need <= 0:
        return []
    big, small = opts[0], opts[-1]
    n_big, rem = divmod(need, big[3])
    out = [big] * n_big
    if rem:
        out.append(small if rem <= small[3] else big)
    return out


def plc_design(panel, signals, nodes, opts=None):
    """cards with channel assignment.  role: 'cpu' | 'remote' | 'none'"""
    opts = opts or {}
    fam = FAMILIES.get(panel.get("plc_family") or opts.get("family") or "beckhoff", BECKHOFF)   # model per panel
    role = panel.get("plc_role") or "cpu"
    spare = float(panel.get("spare", opts.get("spare", 20)) or 0) / 100.0
    used = {k: sum(1 for s in signals if s["io"] == k) for k in ("DI", "DO", "AI", "AO")}
    if role == "none":
        return dict(family=fam["key"], family_name=fam["name"], role=role, used=used, cards=[], spare=spare, warnings=[
            "no PLC in this panel - signals listed for a PLC elsewhere"] if any(used.values()) else [])
    head = []
    if role == "remote" and fam["remote"]:
        head.append(fam["coupler"])
    else:
        head.append(fam["cpu"])
        if fam["coupler"]:
            head.append(fam["coupler"])
    onboard = dict(fam["onboard"]) if (role == "cpu" or not fam["remote"]) else {}
    cards, total = [], {}
    for k in ("DI", "DO", "AI", "AO"):
        need = math.ceil(used[k] * (1 + spare)) if used[k] else 0
        need_cards = max(0, need - onboard.get(k, 0))
        cs = _cards_for(fam, k, need_cards)
        cards += cs
        total[k] = sum(c[3] for c in cs) + onboard.get(k, 0)
    extra = []
    rtu = [n for n in nodes if n["proto"] == "MODBUS RTU"]
    if rtu and fam["rs485"]:
        extra.append(fam["rs485"])
    if fam["power"] and panel.get("power_meter", True):
        extra.append(fam["power"])
    body = cards + extra
    if fam["feed"] and len(body) > 10:
        body = body[:10] + [fam["feed"]] + body[10:]
    if fam["end"]:
        body.append(fam["end"])
    rack = head + body
    # channel assignment, card by card in rack order (EPLAN addresses 'DI 1.0': card number . channel)
    slots, k_no = [], 0
    for c in rack:
        slots.append(dict(code=c[0], erp=c[1], kind=c[2], ch=c[3], width=c[4], no=len(slots), sigs=[]))
    queue = {k: [s for s in signals if s["io"] == k] for k in ("DI", "DO", "AI", "AO")}
    if onboard:
        cpu = slots[0]
        cpu["onboard"] = {k: v for k, v in onboard.items() if v}
        for k, v in onboard.items():
            take, queue[k] = queue[k][:v], queue[k][v:]
            for j, s in enumerate(take):
                s.update(card=cpu["no"], ch=j, addr=f"{k} 0.{j}", card_code=cpu["code"])
            cpu.setdefault("osigs", {})[k] = take
    for sl in slots:
        if sl["kind"] in queue:
            take, queue[sl["kind"]] = queue[sl["kind"]][:sl["ch"]], queue[sl["kind"]][sl["ch"]:]
            for j, s in enumerate(take):
                s.update(card=sl["no"], ch=j, addr=f"{sl['kind']} {sl['no']}.{j}", card_code=sl["code"])
            sl["sigs"] = take
    _vendor_addrs(fam["key"], slots)
    for s in signals:
        card = next((sl for sl in slots if sl["no"] == s.get("card")), None)
        if card and s.get("ch") is not None:
            lst = (card.get("addrs") or {}).get(s["io"]) or []
            s["addr_v"] = lst[s["ch"]] if s["ch"] < len(lst) else None
    warns = []
    if len(slots) > fam["max_cards"] + 1:
        warns.append(f"{len(slots) - 1} modules exceed the {fam['name']} limit of {fam['max_cards']} - split the I/O or choose Beckhoff / S7-1500 + ET200SP")
    if role == "remote" and not fam["remote"]:
        warns.append(f"{fam['name']} has no remote I/O coupler here: this panel gets its own CPU")
    return dict(family=fam["key"], family_name=fam["name"], role=role, used=used, total=total, spare=spare, cards=slots,
                warnings=warns, bus=fam["bus"])


def _addr(fam_key, io, idx, onboard=False):
    """vendor I/O address of channel idx (counted over the cards of one kind): Siemens I0.0 / Q0.0 / IW64 / QW80
    (S7-1200 on-board; SM modules from byte 8 / word 96), ET200SP I0.0.., Beckhoff I0.0 / Q0.0 / %IW0 / %QW0,
    Inovance X0..X7 X10.. (octal) / Y / AI / AO"""
    b, bit = idx // 8, idx % 8
    if fam_key in ("siemens", "s7-1215"):
        if io == "DI":
            return f"I{b if onboard else 8 + b}.{bit}"
        if io == "DO":
            return f"Q{b if onboard else 8 + b}.{bit}"
        if io == "AI":
            return f"IW{64 + 2 * idx if onboard else 96 + 2 * idx}"
        return f"QW{80 + 2 * idx if onboard else 96 + 2 * idx}"
    if fam_key == "beckhoff":
        # digital as I0.0..I0.7, I1.0.. / Q0.0.. continuous over the cards (electrical team 2026-11-16, was %IX / %QX)
        return {"DI": f"I{b}.{bit}", "DO": f"Q{b}.{bit}", "AI": f"%IW{idx}", "AO": f"%QW{idx}"}[io]
    if fam_key == "inovance":
        return {"DI": f"X{b}{bit}", "DO": f"Y{b}{bit}", "AI": f"AI{idx}", "AO": f"AO{idx}"}[io]
    return {"DI": f"I{b}.{bit}", "DO": f"Q{b}.{bit}", "AI": f"IW{64 + 2 * idx}", "AO": f"QW{64 + 2 * idx}"}[io]


def _vendor_addrs(fam_key, slots):
    """card['addrs'] = {io: [address per channel]} and card['addr_range'] (PLC ARRANGEMENT page, I/O pages, I/O list);
    digital cards start on a byte boundary, as the PLC allocates them"""
    cnt = dict(DI=0, DO=0, AI=0, AO=0)
    for sl in slots:
        kinds = [(io, n, True) for io, n in (sl.get("onboard") or {}).items() if n]
        if sl["kind"] in ("DI", "DO", "AI", "AO"):
            kinds.append((sl["kind"], sl["ch"], False))
        addrs, rng = {}, []
        for io, n, ob in kinds:
            if ob:
                lst = [_addr(fam_key, io, j, True) for j in range(n)]
            else:
                lst = [_addr(fam_key, io, cnt[io] + j) for j in range(n)]
                cnt[io] += (-(-n // 8) * 8) if io in ("DI", "DO") else n
            addrs[io] = lst
            if lst:
                rng.append(f"{lst[0]} .. {lst[-1]}" if len(lst) > 1 else lst[0])
        sl["addrs"] = addrs
        sl["addr_range"] = "  |  ".join(rng)


def comm_design(panel, nodes, plc, opts=None):
    """communication devices of the panel: RS485 bus, HART converters, Ethernet switch / HMI / router"""
    opts = opts or {}
    fam = FAMILIES.get(plc["family"], BECKHOFF)
    rtu = [n for n in nodes if n["proto"] == "MODBUS RTU"]
    hart = [n for n in nodes if n["proto"] == "HART"]
    dev = []
    if rtu:
        if fam["rs485"]:
            dev.append(dict(code=fam["rs485"][0], erp=fam["rs485"][1], qty=1, note=f"RS485 Modbus RTU master, {len(rtu)} nodes"))
        elif plc["role"] != "none":
            dev.append(dict(code="RS485-TCP", erp=RTU_CONV, qty=1, note=f"{len(rtu)} Modbus RTU nodes to the PLC (Modbus TCP)"))
    if hart:
        dev.append(dict(code="HART-TCP", erp=HART_CONV, qty=math.ceil(len(hart) / 4.0), note=f"{len(hart)} HART instruments, 4 per converter"))
    h = panel.get("hmi")
    if h in (None, "", "auto"):                                  # auto: the CPU panel carries the plant HMI
        h = (opts.get("hmi") or "7") if plc["role"] == "cpu" else "none"
    hmi = HMI.get(str(h))
    eth = (1 if plc["role"] == "cpu" else 0) + (1 if hmi and hmi[2] else 0) + sum(1 for d in dev if d["code"] in ("HART-TCP", "RS485-TCP")) \
        + (1 if plc["role"] == "cpu" and opts.get("router") else 0) + (1 if plc["role"] == "cpu" and opts.get("scada") else 0)
    if eth > 2:
        dev.append(dict(code="SWITCH", erp=SWITCH, qty=1, note=f"{eth} Ethernet devices"))
    if plc["role"] == "cpu" and opts.get("router"):
        dev.append(dict(code="ROUTER", erp=ROUTER, qty=1, note="remote monitoring"))
    return dict(rtu=rtu, hart=hart, devices=dev, hmi=hmi, eth=eth)


# ------------------------------------------------------------------------------------------------ components (mm)
def sw_size(f):
    """feeder switchgear footprint: MPCB GV2ME (45 x 89) up to 32 A, GV3 (55 x 140) to 80 A, GV4 above; MCB / MCCB by amps"""
    if f.get("sw", "MPCB") == "MPCB":
        top = float(f.get("mcb") or 1)
        if top <= 32:
            return (45, 89, 95)
        if top <= 80:
            return (55, 140, 105)
        return (70, 160, 115)
    return mcb_size(f.get("mcb") or 16, f.get("phase") or 3)


def mcb_size(a, phase=3):
    a = float(a or 16)
    if a <= 63:
        return (18 * (3 if phase == 3 else 1), 90, 75)
    if a <= 125:
        return (27 * (3 if phase == 3 else 1), 90, 80)
    if a <= 250:
        return (105, 165, 95)
    if a <= 400:
        return (140, 255, 110)
    if a <= 630:
        return (185, 275, 115)
    return (210, 280, 160)


def cont_size(a):
    a = float(a or 9)
    for lim, s in ((38, (45, 85, 95)), (65, (55, 120, 120)), (95, (70, 125, 125)), (150, (120, 170, 150)), (300, (145, 180, 175))):
        if a <= lim:
            return s
    return (180, 220, 200)


def vfd_size(kw):
    kw = float(kw or 1)
    for lim, s in ((2.2, (90, 230, 180)), (5.5, (135, 270, 195)), (15, (165, 350, 210)), (30, (240, 480, 260)),
                   (55, (250, 650, 265)), (90, (310, 680, 300)), (160, (370, 800, 330))):
        if kw <= lim:
            return s
    return (480, 1000, 380)


def incomer_size(inc):
    """-0Q1: MCB 3P (54 / 81 x 90) up to 125 A, MCCB frames above (WTT-0871: 63 A MCB on the pretreatment panel,
    250 A MCCB on the main and VFD panels)"""
    a = inc.get("rating") or 32
    if inc.get("kind") == "ROTARY SWITCH":
        return (90, 110, 90)
    if inc.get("kind") == "MCB" or a <= 125:
        return (54 if a <= 63 else 81, 90, 80) if inc.get("kind") == "MCB" else (105, 130, 90)
    return mcb_size(max(a, 160), 3)


def term_w(sqmm):
    sq = float(sqmm or 2.5)
    for lim, w in ((4, 6.2), (6, 8.2), (10, 10.2), (16, 12.2), (35, 16.0), (70, 22.0)):
        if sq <= lim:
            return w
    return 27.0


def smps(load_a):
    for a, name, w in ((5, "SMPSANM230 VAC24 VDC5ANIL", 40), (10, "SMPS-SMPS-ANM-230 VAC-24 VDC-10A-WI", 65),
                       (20, "SMPSANM3PH415VAC24 VDC20ANIL", 85), (40, "SMPSANM3PH415VAC24 VDC40ANIL", 125)):
        if load_a <= a:
            return dict(amps=a, erp=name, width=w)
    return dict(amps=40, erp="SMPSANM3PH415VAC24 VDC40ANIL", width=125, qty=math.ceil(load_a / 40.0))


# ------------------------------------------------------------------------------------------------ enclosures (ERP)
WM_SIZES = [(400, 500, 210), (600, 600, 300), (600, 800, 300), (800, 800, 250), (800, 1000, 300), (800, 1200, 300)]
FM_SIZES = [(w, h, d) for h in (1800, 2000) for w in (600, 800, 1000, 1200) for d in (500, 600)]
ERP_ENCL = {
    ("WM", 400, 500, 210): "PANEL ENCLOSURE-PE-SHEET STEEL-WM-RAL7035-1.6MM-2.0MM-3.0MM-2.0MM-TOB-TOB-400mm(W) X 500mm(H) X 210mm(D)-IP 66-WOC",
    ("WM", 600, 600, 300): "PANEL ENCLOSURE-PE-WM-RAL7035-1.6MM-2.0MM-3.0MM-2.0MM-TOB-TOB-600mm(W)x600mm(H)x300mm(D)-IP55-WOC",
    ("WM", 600, 800, 300): "PANEL ENCLOSURE-PE-WM-RAL7035-1.6MM-2.0MM-3.0MM-2.0MM-TOB-TOB-600mm(W)x800mm(H)x300mm(D)-IP 65-WOC",
    ("WM", 800, 800, 250): "PANEL ENCLOSURE-PE-WM-RAL7035-1.6MM-2.0MM-3.0MM-2.0MM-TOB-TOB-800MM(W) X 800MM(H) X 250MM(D)-IP55-WOC",
    ("WM", 800, 1000, 300): "PANEL ENCLOSURE-PE-WM-RAL7035-1.6MM-2.0MM-3.0MM-2.0MM-TOB-TOB-800mm(W)x1000mm(H)x300mm(D)-IP 65-WOC",
    ("WM", 800, 1200, 300): "PANEL ENCLOSURE-PE-SHEET STEEL-WM-RAL7035-1.6MM-2.0MM-3.0MM-2.0MM-BOTTOM-BOTTOM-800mm(W)x1200mm(H)x300mm(D)-IP 66-WOC",
    ("FM", 600, 2000, 600): "PANEL ENCLOSURE-PE-FM-RAL7035-1.6MM-2.0MM-3.0MM-2.0MM-TOP-TOP-600mm(W)x2000mm(H)x600mm(D)-IP55-NIL",
    ("FM", 800, 2000, 600): "PANEL ENCLOSURE-PE-FM-RAL7035-1.6MM-2.0MM-3.0MM-2.0MM-TOP-TOP-800mm(W)x2000mm(H)x600mm(D)-IP55-NIL",
    ("FM", 1000, 2000, 600): "PANEL ENCLOSURE-PE-FM-RAL7035-1.6MM-2.0MM-3.0MM-2.0MM-TOP-TOP-1000mm(W)x2000mm(H)x600mm(D)-IP55-NIL",
    ("FM", 1200, 2000, 600): "PANEL ENCLOSURE-PE-FM-RAL7035-1.6MM-2.0MM-3.0MM-2.0MM-TOP-TOP-1200mm(W)x2000mm(H)x600mm(D)-IP55-NIL",
    ("FM", 600, 2000, 500): "PANEL ENCLOSURE-PE-FM-RAL7035-1.6MM-2.0MM-3.0MM-2.0MM-TOP-TOP-600X2000X500-IP55-NIL",
    ("FM", 800, 2000, 500): "PANEL ENCLOSURE-PE-FM-RAL7035-1.6MM-2.0MM-3.0MM-2.0MM-TOP-TOP-800X2000X500-IP55-NIL",
    ("FM", 1200, 2000, 500): "PANEL ENCLOSURE-PE-FM-RAL7035-1.6MM-2.0MM-3.0MM-2.0MM-TOP-TOP-1200X2000X500-IP55-NIL",
    ("FM", 1000, 2000, 500): "PANEL ENCLOSURE-PE-FM-RAL7035-1.6MM-1.6MM-3.0MM-3.0MM-BOTTOM-BOTTOM-1000X2000X500-IP55-WOC",
    ("FM", 800, 1800, 500): "PANEL ENCLOSURE-PE-FM-RAL7035-1.6MM-2.0MM-3.0MM-2.0MM-TOP-TOP-800mm(W)x1800mm(H)x500mm(D)-IP55-WOC",
    ("FM", 600, 1800, 500): "PANEL ENCLOSURE-PE-FM-RAL7035-1.6MM-2.0MM-3.0MM-2.0MM-TOP-TOP-600mm(W)x1800mm(H)x500mm(D)-IP55-NIL",
    ("FM", 1200, 1800, 500): "PANEL ENCLOSURE-PE-FM-RAL7035-1.6MM-2.0MM-3.0MM-2.0MM-TOP-TOP-1200mm (W) X 1800mm (H) X 500mm (D)-IP55-NIL",
    ("FM", 1000, 1800, 600): "PANEL ENCLOSURE-PE-SHEET STEEL-FM-RAL7035-1.6MM-2.0MM-3.0MM-2.0MM-TOP-TOP-1000X1800X600-IP55-NIL",
    ("FM", 1200, 1800, 600): "PANEL ENCLOSURE-PE-FM-RAL7035-1.6MM-2.0MM-3.0MM-2.0MM-TOP-TOP-1200X1800X600-IP55-NIL",
    ("FM", 800, 1800, 600): "PANEL ENCLOSURE-PE-FM-RAL7035-1.6MM-2.0MM-2.0MM-3.0MM-BOTTOM-BOTTOM-800X1800X600-IP55-WOC",
    ("FM", 600, 1800, 600): "PANEL ENCLOSURE-PE-FM-RAL7035-1.6MM-2.0MM-2.0MM-3.0MM-BOTTOM-BOTTOM-600X1800X600-IP55-WC",
}
SIDE_PANEL = {(2000, 600): "SIDE PANEL-SD-RAL7035-1.6MM-1.6MM-2000mm(H)x600(D)-IP55",
              (2000, 500): "SIDE PANEL-SD-RAL7035-1.6MM-1.6MM-2000X500-IP55",
              (1800, 500): "SIDE PANEL-SD-RAL7035-1.6MM-2.0MM-1800mm(H)x500mm(D)-IP55",
              (1800, 600): "SIDE PANEL-SD-RAL7035-1.6MM-2.0MM-1800X600-IP55"}
ENCL_MAKES = ("RSV AUTOMATION PRODUCTS", "RITTAL", "BOOMING AUTOMATION", "REXEL / AS APPROVED")
SWG_MAKES = ("SCHNEIDER", "SIEMENS", "L&T (LAURITZ KNUDSEN)", "ABB")
VFD_MAKES = ("DANFOSS", "ABB", "SCHNEIDER", "YASKAWA", "DELTA", "SIEMENS")


def encl_name(mount, w, h, d, ip="IP55"):
    n = ERP_ENCL.get((mount, w, h, d))
    if n:
        return n
    if mount == "WM":
        return f"PANEL ENCLOSURE-PE-WM-RAL7035-1.6MM-2.0MM-3.0MM-2.0MM-TOB-TOB-{w}mm(W)x{h}mm(H)x{d}mm(D)-{ip}-WOC"
    return f"PANEL ENCLOSURE-PE-FM-RAL7035-1.6MM-2.0MM-3.0MM-2.0MM-TOP-TOP-{w}mm(W)x{h}mm(H)x{d}mm(D)-{ip}-NIL"


def _candidates(mount):
    out = []
    if mount in ("auto", "WM"):
        out += [dict(mount="WM", sections=[w], h=h, d=d) for w, h, d in WM_SIZES]
    if mount in ("auto", "FM"):
        singles = sorted(FM_SIZES, key=lambda s: (s[0] * s[1], s[2]))
        out += [dict(mount="FM", sections=[w], h=h, d=d) for w, h, d in singles]
        for n in range(2, 9):                                    # line-ups: 1200 sections + one smaller section
            for last in (600, 800, 1000, 1200):
                secs = [1200] * (n - 1) + [last]
                for d in (600, 500):
                    out.append(dict(mount="FM", sections=secs, h=2000, d=d))
    return out


# ------------------------------------------------------------------------------------------------ plate items
def plate_items(panel, plc, comm):
    """components to mount: [dict(zone, w, h, d, label, kind)] in zone order"""
    items = []
    inc = panel["incomer"]
    feeders = panel.get("feeders") or []
    jb = is_jb(panel)
    if jb:                                                     # junction box (WTT-0871 JB-1..5): fed 24 V DC / 230 V AC from the main panel
        items.append(dict(zone=0, w=36 * 4, h=90, d=75, label="-1F1 -1F2, -F1..", sub="MCB / FUSES", kind="mcb"))
    else:
        w, h, d = incomer_size(inc)
        items.append(dict(zone=0, w=w, h=h, d=d, label=f"-0Q1 {inc['rating']}A", sub=inc["kind"], kind="incomer"))
        items.append(dict(zone=0, w=3 * 42, h=50, d=45, label="-CT1..3", sub=inc.get("ct") or "", kind="ct"))
        items.append(dict(zone=0, w=96, h=96, d=70, label="-EM1", sub="ENERGY METER", kind="meter", door=True))
        items.append(dict(zone=0, w=45, h=100, d=90, label="-A10", sub="RS485 TO ETH", kind="comm"))
        items.append(dict(zone=0, w=120, h=110, d=120, label="-1T1 1KVA", sub="415/230V", kind="trafo"))
        items.append(dict(zone=0, w=36 * 4 + 18 * 2, h=90, d=75, label="-F1..F5, 1F1..1F8", sub="CONTROL MCB / FUSES", kind="mcb"))
        items.append(dict(zone=0, w=45, h=85, d=95, label="-K0", sub="CONTROL ON 9A", kind="relay"))
    n_ai = plc["used"].get("AI", 0)
    n_do = plc["used"].get("DO", 0)
    n_di = plc["used"].get("DI", 0)
    n_ao = plc["used"].get("AO", 0)
    load = 0.0
    if plc.get("role") != "none":
        fam = FAMILIES.get(plc["family"], BECKHOFF)
        load = (fam["cpu_24v"] if plc["role"] == "cpu" else 0.3) + fam["card_24v"] * len(plc["cards"]) + 0.006 * n_di + 0.022 * n_ai
        load += 0.022 * n_ao
        # DO loads: slim relay coils / solenoids ~0.03 A (the contactor coils are 230 V AC on the control transformer)
        load += sum(0.03 for s in plc.get("_signals", []) if s["io"] == "DO")
    if comm.get("hmi") and comm["hmi"][2]:
        load += 0.7
    load += 0.25 * (1 + sum(dd.get("qty", 1) for dd in comm.get("devices") or []))     # + the RS485 converter of the meter
    ps = smps(max(1.0, load * 1.25))
    if not jb:                                                 # a JB takes its 24 V from the main panel (WTT-0871 JB page 4)
        items.append(dict(zone=1, w=ps["width"], h=125, d=125, label=f"-T1 SMPS {ps['amps']}A", sub="230VAC/24VDC", kind="smps"))
    if plc.get("role") != "none":
        rack_w = sum(c["width"] for c in plc["cards"])
        items.append(dict(zone=1, w=rack_w, h=100 if plc["family"] == "beckhoff" else 100, d=110, label="-A PLC", sub=plc["family_name"],
                          kind="plc", split=True, unit=min([c["width"] for c in plc["cards"] if c["width"]] or [12])))
    for dd in comm.get("devices") or []:
        for _ in range(int(dd.get("qty", 1))):
            items.append(dict(zone=1, w=45 if dd["code"] != "SWITCH" else 60, h=100, d=90, label=dd["code"], sub="COMM", kind="comm"))
    n_rel = sum(1 for s in plc.get("_signals", []) if s["io"] == "DO" and s["src"] in ("sr", "relay", "valve"))
    if n_rel:
        items.append(dict(zone=1, w=n_rel * 6.2, h=90, d=80, label=f"-SR1..{n_rel}", sub="SLIM RELAYS 24VDC", kind="relays",
                          split=True, unit=6.2))
    import elec_vfd as ev
    n_th = sum(1 for f in feeders if f.get("thermistor") and not ev.thermistor_on_drive(f))
    if n_th:
        items.append(dict(zone=1, w=n_th * 22.5, h=90, d=80, label=f"-R21..{20 + n_th}", sub="THERMISTOR RELAYS", kind="relays",
                          split=True, unit=22.5))
    for f in feeders:
        mcb = f.get("mcb") or 16
        mw, mh, md = sw_size(f)
        st = f.get("starter")
        n = f["no"]
        swt = f.get("sw_text") or f"{f.get('mcb_type') or 'MPCB'} {es_fmt(mcb)}A"
        qtag = f"-Q{n}" if f.get("sw", "MPCB") == "MPCB" else f"-F{n}"
        if st == "VFD" or st == "SOFT":
            vw, vh, vd = vfd_size(f.get("vfd") or f.get("kw"))
            items.append(dict(zone=2, w=max(mw, vw) + 10, h=mh + 40 + vh, d=max(md, vd), label=f"-U{f['no']}",
                              sub=f"{'VFD' if st == 'VFD' else 'SOFT'} {es_fmt(f.get('vfd') or f.get('kw'))}kW", kind="drive",
                              mcb=swt, feeder=f["no"], parts=[(f.get("sw", "MPCB"), mw, mh), (st, vw, vh)],
                              tags=[(qtag, f.get("sw_rating") or f"{es_fmt(mcb)}A", mw, mh), (f"-U{f['no']}", f"{es_fmt(f.get('vfd') or f.get('kw'))}kW VFD", vw, vh)]))
            if f.get("reactor"):
                items.append(dict(zone=2, w=150, h=150, d=150, label=f"-LR{f['no']}", sub="LINE REACTOR", kind="reactor", feeder=f["no"]))
            continue
        a = _cont_a(f)
        cw, ch, cd = cont_size(a)
        k = 3 if st == "SD" else 1
        conts = str(f.get("contactor") or "-").split("-") if st == "SD" else [str(f.get("contactor") or "-")]
        amp = lambda v: f"{str(v).rstrip('A')}A" if str(v or "-").strip("-A ") else ""   # '-' (kW missing) -> no rating
        ktags = [(f"-K{n}{s}", amp(c_), cw, ch) for s, c_ in zip(("M", "D", "S"), conts)] if st == "SD" else \
                [(f"-K{n}", amp(conts[0]), cw, ch)]
        has_olr = f.get("olr") not in (None, "-", "")
        items.append(dict(zone=2, w=max(mw, cw * k + 6 * (k - 1)) + 10, h=mh + 40 + ch + (55 if has_olr else 0), d=max(md, cd),
                          label=f"{qtag}/-K{n}", sub=f"{f.get('contactor') or '-'}A {f.get('olr') or ''}".strip(), kind="starter", feeder=n,
                          mcb=swt, parts=[(f.get("sw", "MPCB"), mw, mh), ("K", cw * k, ch)] + ([("OLR", cw, 55)] if has_olr else []),
                          tags=[(qtag, f.get("sw_rating") or f"{es_fmt(mcb)}A", mw, mh)] + ktags
                               + ([(f"-QR{n}", amp(f.get("olr")), cw, 55)] if has_olr else [])))
    # terminals: power (-XM), control (-X1 DI/DO, -XA analogue)
    pw = sum(4 * term_w(f.get("cable") or 2.5) for f in feeders)
    if pw:
        items.append(dict(zone=3, w=pw, h=60, d=60, label="-X1 MOTOR TERMINALS", sub=f"{4 * len(feeders)} WAYS", kind="terms", split=True,
                          unit=term_w(2.5) * 4))
    ctl = (2 * n_di + 2 * n_do + 3 * n_ai + 2 * n_ao) * 5.2 + 40
    items.append(dict(zone=3, w=ctl, h=60, d=60, label="-X2..-X5 CONTROL TERMINALS", sub=f"{2 * n_di + 2 * n_do + 3 * n_ai + 2 * n_ao} WAYS",
                      kind="terms", split=True, unit=5.2 * 4))
    if inc.get("rating", 0) <= 100 and not jb:
        items.append(dict(zone=3, w=4 * term_w(es_cable(inc)), h=60, d=60, label="-X0 INCOMING", sub="", kind="terms"))
    if jb:
        items.append(dict(zone=3, w=12 * 5.2, h=60, d=60, label="-X8 24VDC / -X9 230VAC", sub="", kind="terms"))
    return items, ps, load


def is_jb(panel):
    """junction box = remote I/O box without motor feeders (instruments / valves / flow meters only), as WTT-0871 JB-1..5;
    the engineer may also flag a panel `jb` or name it JB-n"""
    if panel.get("jb"):
        return True
    if panel.get("feeders"):
        return False
    return bool(panel.get("instruments")) or str(panel.get("name") or "").strip().upper().startswith("JB")


def _needs_mfm(panel, plc):
    """every WTT 2026 panel (WTT-0871 pretreatment / main / VFD) meters its incomer: CTs + SELEC MFM384 + RS485-Ethernet"""
    return True


def es_fmt(v):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return "-"
    return f"{v:g}"


def es_cable(inc):
    m = re.search(r"x\s*([\d.]+)\s*SQMM", str(inc.get("incoming_cable") or ""))
    return float(m.group(1)) if m else 16


def door_items(panel, comm):
    """WTT-0871 door: R Y B lamps, selector 2P 24 V DC, ACK / RESET / CONTROL ON push buttons, E-stop, incomer handle,
    HMI, and one local selector switch per agitator / dosing pump that runs without the PLC"""
    n = sum(1 for f in panel.get("feeders") or [] if f.get("local_sel"))
    items = 3 + 1 + 3 + 1 + 1 + n
    hmi = comm.get("hmi")
    return dict(devices=items, hmi=hmi[2] if hmi and hmi[2] else None)


def busbar(rating):
    """copper busbar per phase for the incomer rating (WTT inner GA note 'R Y B BUSBAR ... 25W X 3H')"""
    for lim, s in ((100, (20, 3)), (250, (25, 5)), (400, (30, 10)), (630, (40, 10)), (800, (50, 10))):
        if rating <= lim:
            return s
    return (100, 10)


def pack(items, candidate, inc_rating=0):
    """shelf packing of the plate items on the candidate's mounting plates (WTT 2025 inner GA: 60 x 100 horizontal and
    80 x 100 side cable ducts on floor panels, 40 / 60 on wall panels, bottom gland zone; a busbar chamber with R Y B
    busbars at the left of the first section, no neutral bar when the incomer is above 63 A); returns placements or None"""
    mount = candidate["mount"]
    H = candidate["h"]
    duct, side = (60.0, 80.0) if mount == "FM" else (40.0, 60.0)
    plates = []
    for w in candidate["sections"]:
        pw = w - (60 if mount == "FM" else 50)
        ph = H - (200 if mount == "FM" else 60)
        x0, x1 = side + 8.0, pw - side - 8.0                  # side wiring ducts
        y_top = ph - 30.0 - duct                              # top duct
        y_min = 230.0 if mount == "FM" else 70.0              # bottom cable entry / gland zone
        plates.append(dict(w=pw, h=ph, x0=x0, x1=x1, top=y_top, ymin=y_min, items=[], ducts=[ph - 30.0 - duct / 2],
                           duct=duct, side=side, bus=None))
    if mount == "FM" and inc_rating > 63:                     # busbar chamber in the first section
        bw = 210.0 if inc_rating <= 400 else 260.0
        p0 = plates[0]
        if p0["x1"] - p0["x0"] - bw > 250:
            # R Y B busbars (no neutral bar) at the LEFT of the incomer section (electrical team 2026-11-16)
            p0["bus"] = dict(x0=p0["x0"], x1=p0["x0"] + bw - side - 8.0, size=busbar(inc_rating))
            p0["x0"] += bw
    # line-ups (electrical team 2026-11-16): first section = incomer 0Q1 + busbar + transformer (zone 0), last section =
    # PLC, SMPS and control relays (zone 1) from its top; starters / drives (zone 2) fill from the first section on,
    # terminals (zone 3) after them.  A single section keeps the old order 0, 1, 2, 3 top to bottom.
    cur = [dict(x=pl["x0"], y=pl["top"], h=0.0, zone=None) for pl in plates]

    def close(pi):
        """close plate pi's open shelf (cable duct + clearance under it) and start the next one at the left duct"""
        c_, pl_ = cur[pi], plates[pi]
        if c_["h"] > 0:
            c_["y"] -= c_["h"] + pl_["duct"] + 10.0
            pl_["ducts"].append(c_["y"] + pl_["duct"] / 2 + 5.0)
        c_["x"], c_["h"] = pl_["x0"], 0.0

    def place(p, start):
        for pi in range(start, len(plates)):
            pl, c_ = plates[pi], cur[pi]
            if p["w"] > pl["x1"] - pl["x0"] + 1e-6:
                continue
            if c_["zone"] != p["zone"]:
                close(pi)
                c_["zone"] = p["zone"]
            if c_["x"] + p["w"] > pl["x1"] + 1e-6:
                close(pi)
            if c_["y"] - max(c_["h"], p["h"]) < pl["ymin"]:
                continue
            pl["items"].append(dict(p, x=c_["x"], y=c_["y"] - p["h"]))
            c_["x"] += p["w"] + 8.0
            c_["h"] = max(c_["h"], p["h"])
            return pi
        return None

    last = len(plates) - 1
    order = sorted(items, key=lambda it: (0, 1, 2, 3).index(it["zone"]) if it["zone"] in (0, 1, 2, 3) else 4) if last else items
    pos, pi_last = {0: 0, 1: last, 2: 0, 3: 0}, 0
    for it in order:
        parts = [it]
        room = plates[0]["x1"] - plates[0]["x0"]
        if it.get("split") and it["w"] > room:                 # PLC rack, relays, terminals continue on the next rail
            unit = it.get("unit") or 20
            per = max(1, int(room // unit)) * unit
            parts, left = [], it["w"]
            while left > 1e-6:
                parts.append(dict(it, w=min(per, left)))
                left -= per
        for p in parts:
            z = p["zone"]
            start = pos.get(z, 0) if last else pi_last
            got = place(p, start)
            if got is None:
                return None
            pos[z] = got
            if z == 2:
                pos[3] = max(pos[3], got)
            pi_last = max(pi_last, got)
    used_h = plates[pi_last]["top"] - (cur[pi_last]["y"] - cur[pi_last]["h"])
    return dict(plates=plates, last_plate=pi_last, used_h=used_h)


def size_panel(panel, plc, comm, opts=None):
    """smallest enclosure (ERP sizes, wall / floor mount, line-ups) whose plates, door and depth fit"""
    items, ps, load = plate_items(panel, plc, comm)
    depth_need = max([it["d"] for it in items] + [0]) + 80
    door = door_items(panel, comm)
    mount = (panel.get("mount") or "auto").upper() if panel.get("mount") not in (None, "", "auto") else "auto"
    fixed = panel.get("size")                                     # 'FM:1200x2000x600' / 'FM:1200+800x2000x600'
    cands = []
    if fixed:
        m = re.match(r"(WM|FM):([\d+]+)x(\d+)x(\d+)", str(fixed))
        if m:
            cands = [dict(mount=m.group(1), sections=[int(v) for v in m.group(2).split("+")], h=int(m.group(3)), d=int(m.group(4)))]
    if not cands:
        cands = _candidates(mount)
        big = (panel.get("incomer") or {}).get("rating", 0) > 100 or any((f.get("kw") or 0) > 15 for f in panel.get("feeders") or [])
        if mount == "auto" and big:
            cands = [c for c in cands if c["mount"] == "FM"]
    best, notes = None, []
    for c in cands:
        if c["d"] < depth_need and not fixed:
            continue
        door_w = sum(c["sections"]) - 120 * len(c["sections"])
        per_row = max(1, int(door_w // 45))
        door_h = math.ceil(door["devices"] / per_row) * 50 + (door["hmi"][1] + 60 if door["hmi"] else 0) + 140
        if door_h > c["h"] - (450 if c["mount"] == "FM" else 120) and not fixed:
            continue
        r = pack(items, c, (panel.get("incomer") or {}).get("rating") or 0)
        if r is None:
            if fixed:
                notes.append("the chosen size is too small for the components - auto size suggested")
            continue
        best = dict(c, **r)
        break
    if best is None:
        c = cands[-1] if cands else dict(mount="FM", sections=[1200] * 8, h=2000, d=600)
        best = dict(c, plates=[], last_plate=0, used_h=0)
        if not fixed:
            notes.append("components do not fit the largest line-up - split this panel")
    W = sum(best["sections"])
    best.update(width=W, text=f"{'+'.join(str(s) for s in best['sections'])}MM (W) X {best['h']}MM (H) X {best['d']}MM (D)",
                key=f"{best['mount']}:{'+'.join(str(s) for s in best['sections'])}x{best['h']}x{best['d']}",
                depth_need=depth_need, door=door, smps=ps, load_24v=round(load, 2), notes=notes,
                mount_text="FLOOR MOUNT" if best["mount"] == "FM" else "WALL MOUNT")
    return best


# ------------------------------------------------------------------------------------------------ BOM
def bom(panel, plc, comm, size, opts=None):
    import elec_vfd as _ev
    opts = opts or {}
    swg = panel.get("swg_make") or opts.get("swg_make") or SWG_MAKES[0]
    vfdm = panel.get("vfd_make") or opts.get("vfd_make") or VFD_MAKES[0]
    encm = panel.get("encl_make") or opts.get("encl_make") or ENCL_MAKES[0]
    ip = panel.get("ip") or ("IP55" if size["mount"] == "FM" else "IP65")
    rows = []

    def add(desc, qty, make="", grp="", note=""):
        if qty:
            for r in rows:
                if r["desc"] == desc and r["make"] == make:
                    r["qty"] += qty
                    return
            rows.append(dict(group=grp, desc=desc, qty=qty, make=make, note=note))

    for s in size["sections"]:
        add(encl_name(size["mount"], s, size["h"], size["d"], ip), 1, encm, "ENCLOSURE")
    if size["mount"] == "FM":
        add(SIDE_PANEL.get((size["h"], size["d"]), f"SIDE PANEL-SD-RAL7035-1.6MM-1.6MM-{size['h']}mm(H)x{size['d']}(D)-{ip}"), 2, encm, "ENCLOSURE")
        add("BASE FRAME / PLINTH 100MM RAL7022", len(size["sections"]), encm, "ENCLOSURE")
    inc = panel["incomer"]
    if is_jb(panel):
        add("MCB 2P 10A C-CURVE 10KA (-1F1 24VDC INCOMING)", 1, swg, "INCOMER")
        add("MCB 2P 6A C-CURVE 10KA (-1F2 230VAC INCOMING)", 1, swg, "INCOMER")
        add("FUSE TERMINAL 2A 24VDC (-F1 -F2 PLC, -Fn INSTRUMENTS)", 2 + 2 * len(comm.get("rtu") or []), "", "INCOMER")
    else:
        add(f"{inc['kind']} {inc['rating']}A {inc['poles']} 415V 25KA (MAIN INCOMING -0Q1)", 1, swg, "INCOMER")
        add(f"CURRENT TRANSFORMER {inc.get('ct') or '-'} CLASS 1 (-CT1..3)", 3, "", "INCOMER")
        add(f"ENERGY METER {inc.get('meter') or 'SELEC MFM384-R-C-CE'} RS485 96x96 (-EM1)", 1, "SELEC", "INCOMER")
        add(RTU_CONV + " (ENERGY METER -A10)", 1, "", "INCOMER")
        add("CONTROL TRANSFORMER 1KVA 415/230V (-1T1)", 1, "", "INCOMER")
        add("MCB 2P 6A C-CURVE 10KA (-F1 -F2 -F4 CONTROL / LAP / FAN)", 3, swg, "INCOMER")
        add("MCB 2P 10A C-CURVE 10KA (-F3 SMPS)", 1, swg, "INCOMER")
        add("MCB 2P 2A C-CURVE 10KA (-F5 PANEL LAMP)", 1, swg, "INCOMER")
    jb = is_jb(panel)
    if not jb:
        add("FUSE HOLDER WITH FUSE 2A (-1F1..1F8 METER / PLC / INSTRUMENTS)", 8, swg, "INCOMER")
        add("CONTACTOR 9A 3P 230VAC COIL 1NO+1NC (-K0 CONTROL ON)", 1, swg, "INCOMER")
        add("INDICATION LAMP LED 230V (R / Y / B)", 3, swg, "DOOR")
    for f in panel.get("feeders") or []:
        n = f.get("phase") or 3
        st = f.get("starter")
        sw = f.get("sw") or "MPCB"
        if sw == "MPCB" and f.get("sw_rating") not in (None, "-"):
            mdl = f.get("mpcb_model") or ('GV2P' if (f.get('mcb') or 0) <= 32 else 'GV3P')
            add(f"MPCB {mdl} {f['sw_rating']} (-Q{f['no']})", 1, swg, "FEEDERS")
            if f.get("mpcb_aux"):                       # none on a VFD feeder (the drive gives healthy / running)
                add(f"AUXILIARY CONTACT BLOCK {f['mpcb_aux']} 1NO+1NC (MPCB)", 1, swg, "FEEDERS")
        elif f.get("mcb"):
            add(f"{sw} {'3P' if n == 3 else 'SP'} {es_fmt(f['mcb'])}A {'D-CURVE' if sw == 'MCB' else ''}".strip(), 1, swg, "FEEDERS")
        if st == "SD":
            parts = str(f.get("contactor") or "").split("-")
            models = str(f.get("contactor_model") or "").split("-")
            for k, (p, role) in enumerate(zip(parts, ("MAIN", "DELTA", "STAR"))):
                mdl = models[k] if k < len(models) and models[k] not in ("", "-") else ""
                add(f"CONTACTOR {mdl + ' ' if mdl else ''}{p.rstrip('A')}A 3P 230VAC COIL ({role})", 1, swg, "FEEDERS")
            add("STAR-DELTA TIMER 0-30 S 230VAC", 1, swg, "FEEDERS")
        elif st in ("DOL",) and f.get("contactor") not in (None, "-"):
            mdl = f.get("contactor_model") if f.get("contactor_model") not in (None, "-") else ""
            add(f"CONTACTOR {mdl + ' ' if mdl else ''}{f['contactor']} 3P 230VAC COIL", 1, swg, "FEEDERS")
        if f.get("olr") and f["olr"] != "-":
            add(f"THERMAL OVERLOAD RELAY {f['olr'].rstrip('A')}A", 1, swg, "FEEDERS")
        if st == "VFD":
            add(f"VFD 3P 415V ND {es_fmt(f.get('vfd'))}KW", 1, vfdm, "DRIVES")
            if f.get("reactor"):
                add(f"LINE REACTOR {es_fmt(f.get('vfd'))}KW", 1, vfdm, "DRIVES")
        if st == "SOFT":
            add(f"SOFT STARTER {es_fmt(f.get('kw'))}KW", 1, vfdm, "DRIVES")
        if f.get("thermistor") and not _ev.thermistor_on_drive(f):
            add("THERMISTOR (PTC) RELAY 230VAC 1CO (-R2n)", 1, swg, "FEEDERS")
        if f.get("local_sel"):
            add("SELECTOR SWITCH 2 POS 230VAC 1NO (LOCAL AGITATOR / DOSING)", 1, swg, "DOOR")
            add("INDICATION LAMP LED 230V GREEN", 1, swg, "DOOR")
        if f.get("local_sw") not in (None, "-"):
            add(f"LOCAL ISOLATOR SWITCH {f['local_sw']} IN BOX (MOTOR SIDE)", 1, swg, "FIELD")
            if f.get("local_gland") not in (None, "-"):
                g_, n_ = str(f["local_gland"]).rsplit(" x", 1)
                add(f"CABLE GLAND {g_} (LOCAL SWITCH {f['local_sw']})", int(n_), "LAPP", "FIELD")
        if f.get("cable") and f.get("cores"):           # field power cable + its glands, LAPP part numbers
            runs = int(f.get("runs") or 1)
            part = f" ({f['lapp_part']})" if f.get("lapp_part") else ""
            add(f"LAPP CABLE {f['cores']}C x {es_fmt(f['cable'])} SQMM{part} - METRE", int(round((f.get('cable_m') or 25) * runs)), "LAPP", "FIELD CABLE")
            gp = f" ({f['gland_part']})" if f.get("gland_part") else ""
            if f.get("gland"):                           # panel end, one per run
                add(f"CABLE GLAND {f['gland']} (PANEL END)", runs, "LAPP", "FIELD CABLE")
            add(f"LAPP PVC CABLE GLAND {f.get('gland_motor') or '-'}{gp} (MOTOR END)", runs, "LAPP", "FIELD CABLE")
    if not jb:
        add("SELECTOR SWITCH 2 POS 24VDC 1NO (-S1)", 1, swg, "DOOR")
        add("PUSH BUTTON WHITE 1NO (-S2 ACKNOWLEDGEMENT)", 1, swg, "DOOR")
        add("PUSH BUTTON YELLOW 1NO (-S3 RESET)", 1, swg, "DOOR")
        add("PUSH BUTTON GREEN 1NO WITH LAMP (-S4 CONTROL ON)", 1, swg, "DOOR")
        add("EMERGENCY STOP PUSH BUTTON 40MM MUSHROOM 1NC (-S0)", 1, swg, "DOOR")
        add("HOOTER 230VAC PANEL MOUNT (-H11)", 1, "", "DOOR")
        add("PANEL LAMP 230V WITH DOOR SWITCH + 5/15A SOCKET (LAP)", 1, "", "ACCESSORIES")
        ps = size["smps"]
        add(ps["erp"], ps.get("qty", 1), "OMRON", "CONTROL")
    for c in plc.get("cards") or []:
        add(c["erp"], 1, MAKE_OF.get(plc["family"], ""), "PLC")
    fam = FAMILIES.get(plc["family"], BECKHOFF)
    if fam.get("base"):                                          # ET200SP: every module sits on a base unit
        mods = [c for c in plc.get("cards") or [] if c["kind"] in ("DI", "DO", "AI", "AO", "COMM")]
        if mods:
            add(fam["base"][0][1], 1, "SIEMENS", "PLC")
            add(fam["base"][1][1], len(mods) - 1, "SIEMENS", "PLC")
        if plc.get("role") == "cpu":
            add("PLC-ACC-MEM-6ES7954-8LL04-0AA0", 1, "SIEMENS", "PLC")
    if plc.get("role") == "cpu":
        for code, name in fam["licences"]:
            if code == "TF6255" and not comm["rtu"]:
                continue
            if code == "TF2000" and not comm.get("hmi"):
                continue
            add(name, 1, "BECKHOFF", "PLC")
    if comm.get("hmi"):
        add(comm["hmi"][1], 1, "", "PLC")
    for d in comm.get("devices") or []:
        if d["code"] in (fam["rs485"] or ("",))[0:1]:
            continue
        add(d["erp"], d["qty"], "", "COMMUNICATION", d.get("note", ""))
    n_rel = sum(1 for s in plc.get("_signals", []) if s["io"] == "DO" and s["src"] in ("sr", "relay", "valve"))
    add("SLIM RELAY 24VDC 1CO 6A WITH BASE (-SR, PLC OUTPUT TO 230V CONTROL)", n_rel, "", "CONTROL")
    terms = collections_counter((term_w(f.get("cable") or 2.5) for f in panel.get("feeders") or []))
    for w, k in sorted(terms.items()):
        add(f"TERMINAL BLOCK {_term_sq(w)} SQMM SCREW TYPE (POWER)", 4 * k, "", "TERMINALS")
    u = plc["used"]
    add("TERMINAL BLOCK 2.5 SQMM (CONTROL DI / DO)", 2 * (u.get("DI", 0) + u.get("DO", 0)), "", "TERMINALS")
    add("TERMINAL BLOCK 2.5 SQMM 3-LEVEL SENSOR (ANALOGUE)", u.get("AI", 0) + u.get("AO", 0), "", "TERMINALS")
    add("WIRING DUCT 40X40 PVC + DIN RAIL 35MM (LOT)", 1, "", "ACCESSORIES")
    n_doors = sum(2 if w >= 1000 else 1 for w in size["sections"])         # fans: doors between incomer + HMI doors, 2 side walls
    add("PANEL COOLING FAN 230V WITH FILTER", max(0, n_doors - 2) + 2 if size["mount"] == "FM" else 0, "", "ACCESSORIES")
    add("PANEL LED LIGHT WITH DOOR SWITCH", len(size["sections"]) if size["mount"] == "FM" else 0, "", "ACCESSORIES")
    add("CABLE GLAND DOUBLE COMPRESSION (LOT, AS PER CABLE SCHEDULE)", 1, "", "ACCESSORIES")
    for i, r in enumerate(rows):
        r["no"] = i + 1
    return rows


def collections_counter(it):
    out = {}
    for v in it:
        out[v] = out.get(v, 0) + 1
    return out


def _term_sq(w):
    return {6.2: "4", 8.2: "6", 10.2: "10", 12.2: "16", 16.0: "35", 22.0: "70"}.get(w, "95")


# ------------------------------------------------------------------------------------------------ one call
def design(panel, opts=None):
    """calc_panel output (+ instruments, plc_role, mount, size, makes, spare) -> plc / comm / size / bom / io"""
    opts = opts or {}
    signals, nodes = io_list(panel, opts)
    plc = plc_design(panel, signals, nodes, opts)
    plc["_signals"] = signals
    comm = comm_design(panel, nodes, plc, opts)
    size = size_panel(panel, plc, comm, opts)
    b = bom(panel, plc, comm, size, opts)
    plc.pop("_signals", None)
    hmi = comm.pop("hmi", None)
    comm["hmi"] = dict(name=hmi[0], erp=hmi[1]) if hmi else None
    return dict(io=signals, nodes=nodes, plc=plc, comm=comm, size=size, bom=b,
                summary=dict(DI=plc["used"]["DI"], DO=plc["used"]["DO"], AI=plc["used"]["AI"], AO=plc["used"]["AO"],
                             cards=[c["code"] for c in plc.get("cards") or []], enclosure=size["text"], mount=size["mount_text"],
                             modbus=len(comm["rtu"]), hart=len(comm["hart"])))


# ------------------------------------------------------------------------------------------------ proposal instruments
def plant_instruments(area, flow):
    """P&ID wizard rows of a plant area -> instruments [{system, tag, desc, kind, qty}] (gauges kept as LOCAL)"""
    import pid_wizard as pw
    rows = pw.area_rows(area, flow)
    out = []
    for r in rows:
        if r.get("group") != "instr" or int(float(r.get("qty") or 0)) <= 0:
            continue
        si = int(str(r["id"]).split("|")[0]) if str(r["id"]).split("|")[0].isdigit() else 0
        sysname = (area.get("systems") or [{}])[si].get("name", "") if si < len(area.get("systems") or []) else ""
        k = kind_of(r.get("desc"), r.get("tag"))
        lv = re.findall(r"\b(LOW|MID|HIGH)\b", str(r.get("capacity") or "").upper()) if k == "LF" else []
        n = int(float(r.get("qty") or 1))
        if lv and len(lv) == n:                         # one float per level: own tag and DI text each
            for j, (tg, level) in enumerate(zip(expand_tags(r.get("tag"), n), lv)):
                out.append(dict(id=f"{area['code']}|{r['id']}|{j}", area=area["code"], system=str(sysname).upper(), tag=tg,
                                desc=f"{r.get('desc')} - {level}", kind=k, qty=1, signal=default_signal(k), range=level))
            continue
        out.append(dict(id=f"{area['code']}|{r['id']}", area=area["code"], system=str(sysname).upper(), tag=r.get("tag"),
                        desc=r.get("desc"), kind=k, qty=int(float(r.get("qty") or 1)), signal=default_signal(k), range=r.get("capacity") or ""))
    return out


def ro_instruments(items, code, prefix="RO"):
    """costing tool RO Standard items -> instruments with RO tags (PT-301 ..., EMFM-301 ..., LT, LF, pH, valves)"""
    out, counters = [], {}
    for it in items or []:
        typ = str(it.get("type") or "").upper()
        desc = str(it.get("description") or "").upper()
        k = kind_of(typ + " " + desc)
        if not k or "CONNECTION" in typ + desc or "BALL VALVE" in typ:
            continue
        q = int(round(float(it.get("w_qty") or 0) + float(it.get("sb_qty") or 0)))
        if q <= 0:
            continue
        pre = {"pH": "PH", "EMFM": "EMFM"}.get(k, k)
        start = counters.get(pre, 0)
        counters[pre] = start + q
        a = code + start + 1
        tag = f"{pre}-{a}" + (f" to {a + q - 1}" if q > 1 else "")
        out.append(dict(id=f"{code}|ro|{len(out)}", area=code, system=f"{prefix} SYSTEM", tag=tag, desc=desc.title().upper(),
                        kind=k, qty=q, signal=default_signal(k), range=""))
    return out
