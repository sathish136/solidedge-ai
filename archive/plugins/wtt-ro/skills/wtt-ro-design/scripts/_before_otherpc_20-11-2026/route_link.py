"""Live link between the ROUTE sketches and the pipes (keep this window open while you work).

  python -I route_link.py [<top.asm>]

Every 2 s, while Solid Edge is back in the plain Assembly environment (not inside a sketch or a command),
the ROUTE sketches of every pipe group under the open top assembly are compared with their stored map
(3D DESIGN\ROUTES\<group>.json).  A sketch that was edited (point dragged, dimension changed) is applied at
once with route_tool.refit: elbows and inline parts follow, the stretch pipe of each leg is re-cut to the new
length, the group is saved and the top assembly updated.  The sketch and its dimensions stay as you left them.
Close the window (or Ctrl+C) to stop the link.
"""
import os, sys, time, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pythoncom
import route_tool as rt

app = rt.app
TOP = sys.argv[1] if len(sys.argv) > 1 else None


def top_doc():
    for i in range(1, app.Documents.Count + 1):
        d = app.Documents.Item(i)
        if TOP and d.FullName.lower() == TOP.lower(): return d
        if not TOP and d.FullName.lower().endswith("-ro-000-00.asm"): return d
    return None


def groups(t):
    out = []
    for i in range(1, t.Occurrences.Count + 1):
        o = t.Occurrences.Item(i)
        if not o.OccurrenceFileName.lower().endswith(".asm"): continue
        g = o.OccurrenceDocument; nm = os.path.splitext(os.path.basename(g.FullName))[0]
        if os.path.exists(os.path.join(rt.routes_dir(g.FullName), nm + ".json")): out.append(g)
    return out


def stamp(): return datetime.datetime.now().strftime("%H:%M:%S")


print("ROUTE LINK running - edit a ROUTE sketch, finish the sketch, and the pipes follow.  Close this window to stop.")
last_top = None
while True:
    time.sleep(2)
    try:
        pythoncom.PumpWaitingMessages()
        if app.ActiveEnvironment != "Assembly": continue
        t = top_doc()
        if t is None:
            if last_top: print(stamp(), "top assembly closed - waiting"); last_top = None
            continue
        if last_top != t.FullName:
            last_top = t.FullName; gs = groups(t)
            print(stamp(), "linked:", os.path.basename(t.FullName), "-", len(gs), "pipe groups with ROUTE sketches")
        for g in groups(t):
            ch = rt.changed_routes(g)
            if not ch: continue
            print(stamp(), os.path.basename(g.FullName), "edited:", ", ".join(ch))
            opened = False
            if g.ReadOnly:                       # not activated in place: open the group file itself to write it
                g = app.Documents.Open(g.FullName.replace("/", "\\")); opened = True
            for line in rt.refit(g): print("        ", line)
            if opened:
                try: g.Close()
                except Exception: pass
            t.Activate(); t.UpdateAll()
            print(stamp(), "pipes updated")
    except KeyboardInterrupt:
        break
    except Exception as ex:          # Solid Edge busy (command running, dialog open) - try again next tick
        msg = str(ex)
        if "rejected" not in msg.lower() and "busy" not in msg.lower(): print(stamp(), "skipped:", msg[:120])
