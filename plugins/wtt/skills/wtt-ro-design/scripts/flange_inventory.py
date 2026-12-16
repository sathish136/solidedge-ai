# Read-only inventory of every flange in the REV01 top: group, set, part, DN, face centre, axis, what sits on its face
# (valve / meter / pump / flange / open), and the stub end behind it. Writes 3D DESIGN\flange_inventory.csv.
import sys, math, re, os, csv
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "skid_foul_check.py")).read().split("fouls = []")[0]
src = src.replace(r"WTT-0774-RO-2000KLD\3D DESIGN", r"WTT-0774-RO-2000KLD-REV01\3D DESIGN")
src = src.replace('SKIP = ("WASHER", "NUT", "BOLT", "GASKET", "STUD", "ROD", "SCREW", "CABLE")', 'SKIP = ("WASHER", "NUT", "SCREW", "CABLE")')
sys.argv = ["x", "0.003"]
exec(src)
def gap(a, b): return math.sqrt(sum(max(a[0][k] - b[1][k], 0, b[0][k] - a[1][k]) ** 2 for k in range(3)))
rows = []
FL = [e for e in P if re.match(r"(FLANGE|Flange)", e["name"])]
for f in FL:
    lo, hi = f["ab"]; ext = [hi[k] - lo[k] for k in range(3)]; ax = ext.index(min(ext))
    c = [(lo[k] + hi[k]) / 2 for k in range(3)]
    dn = int(re.search(r"DN(\d+)", f["name"]).group(1))
    touch = [e for e in P if e is not f and gap(e["ab"], f["ab"]) < 0.004 and not e["name"].upper().startswith(("CLAMP", "SQ_TUBE", "REC_TUBE"))]
    kinds = sorted({re.sub(r"[_\- ]?DN.*|\.par.*", "", e["name"].upper())[:22] for e in touch})
    rows.append(dict(group=f["grp"][9:18], set=(f["set"] or "")[:40], flange=f["name"].split(":")[0], dn=dn, axis="xyz"[ax],
                     x=round(c[0], 3), y=round(c[1], 3), z=round(c[2], 3), touching="; ".join(kinds)))
out = os.path.join(os.path.dirname(TOP), "flange_inventory.csv")
with open(out, "w", newline="", encoding="utf-8") as fh:
    wr = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); wr.writeheader(); wr.writerows(rows)
for r in sorted(rows, key=lambda r: (r["group"], r["set"], r["x"])):
    print("%-9s %-34s %-42s DN%-4d %s (%6.3f %6.3f %6.3f) | %s" % (r["group"], r["set"][:34], r["flange"][:42], r["dn"], r["axis"], r["x"], r["y"], r["z"], r["touching"][:110]))
print(len(rows), "flanges ->", out)
