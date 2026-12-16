"""WTT standard values used by the rules (one place to change them)."""

# ro-skid-3d-inputs section 1 / note 1: the only frame tubes allowed (mm)
MAIN_FRAME_TUBES = ("80x80x3", "100x100x3", "100x100x5")
PV_SUPPORT_TUBES = ("50x30x3", "60x40x3", "60x40x5")
INSTRUMENT_SUPPORT_TUBES = ("50x30x3", "50x50x3", "80x80x3")

# Skid allowable envelopes W x H x L (mm)
SKID_STANDARD = (2150, 2150, 7000)
SKID_OPTIONAL = (2150, 2550, 7000)
SKID_MAX_EXCESS_MM = 100            # L1

VESSEL_BRANDS = ("PROTEC", "PENTAIR", "ROPV")
VESSEL_PSI = (450, 600, 1000)

# L3 / L4 / V4
ACTUATOR_CUSHION_MM = 100
TOP_FLANGE_BELOW_FRAME_TOP_MM = 180
GAUGE_HEIGHT_MM = (700, 1500)

# F1 / F2
HP_FLANGE_RATINGS = ("CLASS150", "CLASS300", "PN10", "PN16", "PN25", "PN40", "PN63")
WTT_FLANGE_TYPES = ("ASME(WTT)", "EN(WTT)")

# P13
GASKET_MM = 2

# PV frame builder rule 6
SADDLE_TO_POST_MM = (35, 100)
SADDLE_TO_POST_DEFAULT_MM = 60
RAIL_TO_BASE_BEAM_MIN_MM = 100
FLOOR_TO_BASE_BEAM_MIN_MM = 150

# Panels (V6)
PANEL_SIZE_MM = (600, 600, 230)
