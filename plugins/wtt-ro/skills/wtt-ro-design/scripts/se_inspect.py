"""Inspect an existing Solid Edge assembly: tree, BOM counts, properties, size.

Usage:
    python -I se_inspect.py "<path>.asm" [--json out.json] [--props] [--step out.stp] [--depth N]

Use this to "refer our designs": it tells the agent what a reference skid is
made of (vessels, tubes, pipes, valves, pump) and how big it is, without
anyone opening Solid Edge by hand.  --props additionally opens every unique
part to read its custom properties (description/SIZE/MOC), which is slower.
"""
import argparse
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import se_common as se  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("asm")
    ap.add_argument("--json")
    ap.add_argument("--props", action="store_true")
    ap.add_argument("--step")
    ap.add_argument("--depth", type=int, default=3)
    ap.add_argument("--max", type=int, default=3000)
    a = ap.parse_args()
    path = se.share_path(a.asm)
    se.connect()
    try:
        doc, secs = se.open_doc(path)
        try:
            rng = se.part_range(doc)
            tree = []
            counts = {}
            for depth, name, sub, fn in se.walk_occurrences(doc, a.max):
                if depth <= a.depth:
                    tree.append(dict(depth=depth, name=name, subassembly=sub, file=fn))
                if not sub and name:
                    base = re.sub(r":\d+$", "", name)
                    counts[base] = counts.get(base, 0) + 1
            info = dict(
                assembly=path, open_seconds=secs,
                size_m=dict(x=round(rng[3] - rng[0], 3), y=round(rng[4] - rng[1], 3), z=round(rng[5] - rng[2], 3)),
                range=rng, summary={}, custom=se.get_custom(doc),
                top_level=[t for t in tree if t["depth"] == 0],
                tree=tree, bom=[dict(part=k, qty=v) for k, v in sorted(counts.items(), key=lambda kv: -kv[1])],
            )
            try:
                si = doc.Properties.Item("SummaryInformation")
                for k in ("Title", "Subject", "Author", "Last Author", "Revision Number", "Last Save Date"):
                    try:
                        info["summary"][k] = str(si.Item(k).Value)
                    except Exception:
                        pass
            except Exception:
                pass
            if a.props:
                folder = os.path.dirname(path)
                props = {}
                for row in info["bom"]:
                    p = os.path.join(folder, row["part"])
                    if os.path.exists(p):
                        try:
                            d2, _ = se.open_doc(p)
                            props[row["part"]] = se.get_custom(d2)
                            d2.Close(False)
                        except Exception as e:
                            props[row["part"]] = {"error": str(e)}
                for row in info["bom"]:
                    row["props"] = props.get(row["part"], {})
            if a.step:
                se.export_step(doc, a.step)
                info["step"] = a.step
        finally:
            doc.Close(False)
    finally:
        se.quit_app()
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(info, f, indent=2, default=str)
    print(f"{os.path.basename(path)}  opened in {secs}s  size {info['size_m']} m")
    print("top level:")
    for t in info["top_level"]:
        print(f"  {t['name']}{'  [SUBASM]' if t['subassembly'] else ''}")
    print(f"unique parts: {len(info['bom'])}, total leaf occurrences: {sum(r['qty'] for r in info['bom'])}")
    for r in info["bom"][:40]:
        extra = f"  {r['props']}" if a.props and r.get("props") else ""
        print(f"  {r['qty']:4d} x {r['part']}{extra}")
    if a.json:
        print(f"json: {a.json}")


if __name__ == "__main__":
    main()
