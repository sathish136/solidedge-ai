"""Hide base coordinate systems / reference planes inside every part + assembly file of a PARTS folder (manifest-cached).
    python -I hide_part_refs.py "<PARTS folder>" [glob]
"""
import glob
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import se_common as se  # noqa: E402

folder = sys.argv[1]
pat = sys.argv[2] if len(sys.argv) > 2 else "*.par"
files = sorted(glob.glob(os.path.join(folder, pat)))
if pat == "*.par":
    files += sorted(f for f in glob.glob(os.path.join(folder, "*.asm")) if not os.path.basename(f).upper().startswith("WTT-0774"))
n = se.hide_part_refs(files, os.path.join(folder, "refs_hidden.json"))
print(f"files checked: {len(files)}, changed: {n}")
