"""Crawl the WTT design share and build a searchable JSON index.

Usage:
    python -I index_share.py [--root "\\\\10.15.5.57\\Design share"] [--out <json>] [--max-files N]

The index is what find_reference.py searches, so this must be run once (and
re-run occasionally) before the agent can "refer our designs".  A full crawl
of the share takes a few minutes; progress is printed to stderr.

What gets indexed: Solid Edge files (.asm .par .psm .dft), drawings (.dwg
.pdf .sev .stp .step), and documents (.xlsx .xls .docx .csv).  Creo-style
versioned files (name.prt.12), temp files and thumbnails are skipped, as are
Solid Edge installers and the standard-parts database which are not designs.
"""
import argparse
import json
import os
import re
import sys
import time

DEFAULT_ROOT = r"\\10.15.5.57\Design share"
HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_OUT = os.path.join(os.path.dirname(HERE), "cache", "share_index.json")

KEEP_EXT = {
    ".asm", ".par", ".psm", ".dft",
    ".dwg", ".pdf", ".sev", ".stp", ".step",
    ".xlsx", ".xls", ".docx", ".csv",
}
SKIP_DIRS = {
    "sestandardparts", "solidedge-26", "solidge edge update",
    "$recycle.bin", "system volume information", "solid_edge_2026_2510",
}
VERSIONED = re.compile(r"\.\d+$")            # a0003.prt.12  (Creo versions)
BACKUPISH = re.compile(
    r"(back ?up|\btrash|\bwaste\b|old design|\barchive\b|\bsev\b|\\sev\\|rev-?0\d|\bcopy\b|new folder)",
    re.IGNORECASE,
)
CAPACITY = re.compile(r"(\d+(?:\.\d+)?)\s*-?\s*(KLD|MLD|M3/?HR|M3)", re.IGNORECASE)
PROJECT = re.compile(r"WTT-?\s?(\d{4})", re.IGNORECASE)
RO_HINT = re.compile(r"(^|[^A-Z])RO([^A-Z]|$)|REVERSE|MEMBRANE|PRESSURE VESSEL|\bPV\b|CIP\b|HPP", re.IGNORECASE)


def crawl(root, max_files=None):
    rows = []
    n_seen = 0
    t0 = time.time()
    stack = [root]
    while stack:
        d = stack.pop()
        try:
            it = os.scandir(d)
        except OSError:
            continue
        with it:
            for e in it:
                try:
                    if e.is_dir(follow_symlinks=False):
                        if e.name.lower() in SKIP_DIRS:
                            continue
                        stack.append(e.path)
                        continue
                    name = e.name
                    if name.startswith("~$") or name.lower() == "thumbs.db":
                        continue
                    if VERSIONED.search(name):
                        continue
                    ext = os.path.splitext(name)[1].lower()
                    if ext not in KEEP_EXT:
                        continue
                    st = e.stat(follow_symlinks=False)
                except OSError:
                    continue
                rel = os.path.relpath(e.path, root)
                caps = [(float(m.group(1)), m.group(2).upper()) for m in CAPACITY.finditer(rel)]
                proj = PROJECT.search(rel)
                rows.append({
                    "rel": rel,
                    "name": name,
                    "ext": ext,
                    "size": st.st_size,
                    "mtime": int(st.st_mtime),
                    "backupish": bool(BACKUPISH.search(rel)),
                    "ro": bool(RO_HINT.search(rel)),
                    "capacity": caps[0] if caps else None,
                    "project": ("WTT-" + proj.group(1)) if proj else None,
                })
                n_seen += 1
                if n_seen % 20000 == 0:
                    print(f"  indexed {n_seen} files ({time.time()-t0:.0f}s)...", file=sys.stderr)
                if max_files and n_seen >= max_files:
                    return rows
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--max-files", type=int, default=None)
    a = ap.parse_args()
    if not os.path.isdir(a.root):
        sys.exit(f"share not reachable: {a.root}")
    t0 = time.time()
    rows = crawl(a.root, a.max_files)
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump({"root": a.root, "built": int(time.time()), "count": len(rows), "files": rows}, f)
    by_ext = {}
    for r in rows:
        by_ext[r["ext"]] = by_ext.get(r["ext"], 0) + 1
    print(f"indexed {len(rows)} files in {time.time()-t0:.0f}s -> {a.out}")
    print("by extension:", dict(sorted(by_ext.items(), key=lambda kv: -kv[1])))


if __name__ == "__main__":
    main()
