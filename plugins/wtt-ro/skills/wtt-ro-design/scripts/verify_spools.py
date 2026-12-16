"""Check every spool pipe part in a PARTS folder against the length in its name; wrong ones are deleted (the builder remakes them).
    python -I verify_spools.py "<...\3D DESIGN\PARTS>"
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import se_common as se  # noqa: E402

folder = sys.argv[1]
bad, good = [], 0
for f in sorted(glob.glob(os.path.join(folder, "PIPE_*_L*.par"))):
    m = re.search(r"_L(\d{4})\.par$", f, re.I)
    if not m:
        continue
    L = int(m.group(1)) / 1000.0
    if se.verify_spool(f, L):
        good += 1
    else:
        bad.append(os.path.basename(f))
print(f"spools verified: {good} good, {len(bad)} wrong (deleted)")
for b in bad:
    print("  WRONG LENGTH (deleted):", b)
