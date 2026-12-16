"""VFD terminal library for the electrical set - one entry per drive make, drawn as the EPLAN macro of the WTT-0871
FILTRATION VFD PANEL (user 2026-11-04 'vfd diagram also same like eplan library'): the drive is one long box across the
page with the mains / DC bus / digital input / analogue / safe-torque-off terminals on top, the motor / brake /
RS485 / analogue output / relay terminals below, the make logo, series and the on-board switches / ports in between.

Terminal names are the makers' own (Yaskawa GA700 R/L1, S1..S8, SC, A1, AC, M1/M2, MA/MB/MC; Danfoss 91/L1, 12, 18,
53, 01/02/03 ...).  A name 'n:SUB' is drawn as terminal n with SUB in small text (Danfoss / Siemens numbered terminals).
The 'role' map tells the other pages which terminals carry the PLC signals of a hard-wired drive:
    run      (common, input)     run command from the slim relay -SRn 11/14 (control circuit page)
    running  (a, b)              relay contact closed while running -> PLC DI RUNNING
    healthy  (a, b)              contact closed while the drive has no fault -> PLC DI HEALTHY
    ref      (+, -)              speed reference 4-20 mA from the PLC AO
    fb       (+, -)              output frequency 4-20 mA to the PLC AI
    ptc      (a, b)              motor PTC thermistor input (submersibles: the drive trips, no -R2 relay)
    rs485    (+, -, gnd)         Modbus RTU
"""

LIB = {
    "YASKAWA": dict(
        series="GA700", logo=(30, 90, 175), title="YASKAWA",
        mains=("R/L1", "S/L2", "T/L3"), motor=("U/T1", "V/T2", "W/T3"), pe="PE", shield="SC",
        top=[("DC Bus terminals", ["+1", "-"]),
             ("Multi-function digital inputs", ["S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "SN", "SC", "SP"]),
             ("Multifunction analog inputs", ["E(G)", "RP", "+V", "A1", "A2", "A3", "-V"]),
             ("24VDC input 150mA max", ["AC", "PS"]),
             ("Safe disable inputs", ["H1", "H2", "HC"])],
        bottom=[("", ["+V", "A3"]), ("Braking resistor", ["B1", "B2"]), ("MEMOBUS/Modbus communication", ["D+", "D-", "AC"]),
                ("Analog monitor outputs", ["FM", "AM", "AC"]), ("Pulse train output", ["MP", "AC"]),
                ("Multi-function relay outputs", ["M1", "M2", "M3", "M4", "M5", "M6"]), ("Fault relay output", ["MA", "MB", "MC"])],
        relays=[("M1", "M2", None), ("M3", "M4", None), ("M5", "M6", None), ("MC", "MA", "MB")],
        features=[("toggle", ["EMC filter", "Switch"]),
                  ("dip", ["DIP Switch S1-1", "A1 Volt/Curr. Sel"]), ("dip", ["DIP Switch S1-2", "A2 Volt/Curr. Sel"]),
                  ("dip", ["DIP Switch S1-3", "A3 Volt/Curr. Sel"]), ("ptcsel", ["DIP Switch S4", "A3 AI/PTC Sel."]),
                  ("slide", ["DIP Switch S2", "Term. Res. On/Off"]), ("jumper", ["Jumper S5", "AM/FM Volt./Curr.", "Selection"]),
                  ("rj45", ["RJ45 Port", "RS-232 Comm"]), ("usb", ["USB Port", "Type Mini-B"])],
        role=dict(run=("SC", "S1"), running=("M1", "M2"), healthy=("MB", "MC"), ref=("A1", "AC"), fb=("AM", "AC"),
                  ptc=("+V", "A3"), rs485=("D+", "D-", "AC"))),
    "DANFOSS": dict(
        series="VLT AQUA DRIVE FC 202", logo=(226, 0, 26), title="Danfoss",
        mains=("91:L1", "92:L2", "93:L3"), motor=("96:U", "97:V", "98:W"), pe="99:PE", shield="61",
        top=[("DC bus", ["88:-DC", "89:+DC"]),
             ("Digital inputs / outputs", ["12:+24V", "13:+24V", "18:DI", "19:DI", "27:DI/O", "29:DI/O", "32:DI", "33:DI", "20:COM"]),
             ("Safe Torque Off", ["37:STO"]),
             ("Analog inputs / output", ["50:+10V", "53:AI", "54:AI", "55:COM", "42:AO", "39:COM"])],
        bottom=[("Brake resistor", ["81:R-", "82:R+"]), ("RS485 Modbus RTU / FC", ["61:COM", "68:P+", "69:N-"]),
                ("Relay 1", ["01:COM", "02:NO", "03:NC"]), ("Relay 2", ["04:COM", "05:NO", "06:NC"])],
        relays=[("01:COM", "02:NO", "03:NC"), ("04:COM", "05:NO", "06:NC")],
        features=[("keypad", ["LCP 102", "Graphical keypad"]), ("toggle", ["RFI filter", "Switch"]),
                  ("dip", ["Switch S201", "AI 53 U/I Sel."]), ("dip", ["Switch S202", "AI 54 U/I Sel."]),
                  ("slide", ["Switch S801", "RS485 Term. On/Off"]), ("usb", ["USB Port", "MCT 10 set-up"])],
        role=dict(run=("12:+24V", "18:DI"), running=("04:COM", "05:NO"), healthy=("01:COM", "03:NC"), ref=("53:AI", "55:COM"),
                  fb=("42:AO", "39:COM"), ptc=("50:+10V", "54:AI"), rs485=("68:P+", "69:N-", "61:COM"))),
    "ABB": dict(
        series="ACS580-01", logo=(255, 0, 15), title="ABB",
        mains=("L1", "L2", "L3"), motor=("T1/U", "T2/V", "T3/W"), pe="PE", shield="SCR",
        top=[("DC bus", ["UDC+", "UDC-"]),
             ("X2 & X3 Digital inputs", ["10:+24V", "11:DGND", "12:DCOM", "13:DI1", "14:DI2", "15:DI3", "16:DI4", "17:DI5", "18:DI6"]),
             ("X1 Analog I/O", ["1:SCR", "2:AI1", "3:AGND", "4:+10V", "5:AI2", "6:AGND", "7:AO1", "8:AO2", "9:AGND"]),
             ("X4 Safe torque off", ["34:OUT1", "35:OUT2", "36:SGND", "37:IN1", "38:IN2"])],
        bottom=[("Brake", ["R+", "R-"]), ("X5 EIA-485", ["29:B+", "30:A-", "31:DGND"]),
                ("RO1 Ready", ["19:C", "20:A", "21:B"]), ("RO2 Running", ["22:C", "23:A", "24:B"]), ("RO3 Fault(-1)", ["25:C", "26:A", "27:B"])],
        relays=[("19:C", "21:B", "20:A"), ("22:C", "24:B", "23:A"), ("25:C", "27:B", "26:A")],
        features=[("keypad", ["Assistant", "control panel"]), ("toggle", ["EMC filter", "EMC screw"]),
                  ("slide", ["TERM", "EIA-485 termination"]), ("slide", ["BIAS", "EIA-485 bias"]), ("rj45", ["Panel port", "RJ45"])],
        role=dict(run=("10:+24V", "13:DI1"), running=("22:C", "24:B"), healthy=("25:C", "27:B"), ref=("2:AI1", "3:AGND"),
                  fb=("7:AO1", "9:AGND"), ptc=("10:+24V", "18:DI6"), rs485=("29:B+", "30:A-", "31:DGND"))),
    "SCHNEIDER": dict(
        series="ALTIVAR PROCESS ATV630", logo=(61, 205, 88), title="Schneider",
        mains=("R/L1", "S/L2", "T/L3"), motor=("U/T1", "V/T2", "W/T3"), pe="PE", shield="PE",
        top=[("DC bus", ["PA/+", "PC/-"]),
             ("Digital inputs", ["DI1", "DI2", "DI3", "DI4", "DI5", "DI6", "COM", "24V"]),
             ("Analog I/O", ["10V", "AI1", "AI2", "AI3", "COM", "AQ1", "AQ2"]),
             ("Safe torque off", ["STOA", "STOB", "P24"])],
        bottom=[("Relay R1 (fault)", ["R1A", "R1B", "R1C"]), ("Relay R2", ["R2A", "R2C"]), ("Relay R3", ["R3A", "R3C"])],
        relays=[("R1C", "R1A", "R1B"), ("R2C", "R2A", None), ("R3C", "R3A", None)],
        features=[("keypad", ["Graphic display", "terminal"]), ("slide", ["SW1", "Sink / Source"]),
                  ("toggle", ["EMC filter", "Jumper"]), ("rj45", ["RJ45 port", "Modbus serial"]), ("rj45", ["RJ45 port", "Ethernet"])],
        role=dict(run=("24V", "DI1"), running=("R2A", "R2C"), healthy=("R1A", "R1C"), ref=("AI1", "COM"), fb=("AQ1", "COM"),
                  ptc=("AI3", "COM"), rs485=None)),
    "DELTA": dict(
        series="C2000 PLUS", logo=(0, 103, 177), title="DELTA",
        mains=("R/L1", "S/L2", "T/L3"), motor=("U/T1", "V/T2", "W/T3"), pe="PE", shield="PE",
        top=[("DC bus", ["+1", "+2/B1", "-"]),
             ("Digital inputs", ["FWD", "REV", "MI1", "MI2", "MI3", "MI4", "MI5", "MI6", "DCM", "+24V"]),
             ("Analog inputs", ["+10V", "AVI", "ACI", "AUI", "ACM"]),
             ("Safe torque off", ["S1", "S2", "SCM"])],
        bottom=[("Brake", ["B1", "B2"]), ("RS-485", ["SG+", "SG-", "GND"]), ("Analog outputs", ["AFM1", "AFM2", "ACM"]),
                ("Relay 1 (fault)", ["RA1", "RB1", "RC1"]), ("Relay 2", ["RA2", "RB2", "RC2"])],
        relays=[("RC1", "RA1", "RB1"), ("RC2", "RA2", "RB2")],
        features=[("keypad", ["KPC-CC01", "keypad"]), ("dip", ["SW2", "AVI 0-10V / 4-20mA"]), ("dip", ["SW3", "ACI 0-10V / 4-20mA"]),
                  ("slide", ["SW1", "RS485 Term. 120 Ohm"]), ("slide", ["SINK / SOURCE", "Selection"]), ("rj45", ["RJ45 Port", "RS485"])],
        role=dict(run=("DCM", "FWD"), running=("RA2", "RC2"), healthy=("RB1", "RC1"), ref=("ACI", "ACM"), fb=("AFM1", "ACM"),
                  ptc=("AUI", "ACM"), rs485=("SG+", "SG-", "GND"))),
    "SIEMENS": dict(
        series="SINAMICS G120 CU240E-2 / PM240-2", logo=(0, 153, 153), title="SIEMENS",
        mains=("L1", "L2", "L3"), motor=("U2", "V2", "W2"), pe="PE", shield="PE",
        top=[("DC link", ["DCP", "DCN"]),
             ("Digital inputs", ["9:+24V", "28:GND", "69:COM1", "34:COM2", "5:DI0", "6:DI1", "7:DI2", "8:DI3", "16:DI4", "17:DI5"]),
             ("Analog inputs", ["1:+10V", "2:GND", "3:AI0+", "4:AI0-", "10:AI1+", "11:AI1-"]),
             ("Motor temp.", ["14:T1", "15:T2"])],
        bottom=[("Brake resistor", ["R1", "R2"]), ("RS485", ["29:P", "30:N"]), ("Analog outputs", ["12:AO0+", "13:GND", "26:AO1+", "27:GND"]),
                ("DO0 (fault)", ["18:NC", "19:NO", "20:COM"]), ("DO1", ["21:NO", "22:COM"]), ("DO2", ["23:NC", "24:NO", "25:COM"])],
        relays=[("20:COM", "19:NO", "18:NC"), ("22:COM", "21:NO", None), ("25:COM", "24:NO", "23:NC")],
        features=[("keypad", ["IOP-2", "operator panel"]), ("dip", ["DIP AI0", "U / I Sel."]), ("dip", ["DIP AI1", "U / I Sel."]),
                  ("slide", ["Bus", "termination"]), ("usb", ["USB Port", "STARTER / Startdrive"])],
        role=dict(run=("9:+24V", "5:DI0"), running=("21:NO", "22:COM"), healthy=("18:NC", "20:COM"), ref=("3:AI0+", "4:AI0-"),
                  fb=("12:AO0+", "13:GND"), ptc=("14:T1", "15:T2"), rs485=("29:P", "30:N", None))),
}
DEFAULT = "DANFOSS"                         # elec_plc.VFD_MAKES[0], the BOM make when the panel names none


def make_key(make):
    m = str(make or "").upper()
    for k in LIB:
        if k in m:
            return k
    return DEFAULT


def lib(make):
    return LIB[make_key(make)]


def tname(t):
    """'53:AI' -> '53' (terminal name on the drawing and in the ferrule list)"""
    return str(t).split(":")[0]


def term(make, role, i=0):
    """terminal name of a role ('run', 0) -> 'S1' / '18' ..; None when the make has no such terminal"""
    r = lib(make)["role"].get(role)
    return tname(r[i]) if r and i < len(r) and r[i] else None


def dev(make, n, role):
    """'-U3 M1/M2' as the I/O list device of a drive contact"""
    r = lib(make)["role"].get(role) or ()
    return f"-U{n} " + "/".join(tname(t) for t in r[:2] if t)


def thermistor_on_drive(f):
    """a VFD motor's PTC goes to the drive's thermistor input (WTT-0871 HPP pages: -X2 -> +V / A3), no -R2 relay"""
    return bool(f.get("thermistor")) and f.get("starter") == "VFD"
