"""Clone an existing WTT skid design (a folder with a top assembly) into a new
project folder under a new drawing number, keeping all links intact.

Usage:
    python -I copy_reference.py "<share>\\...\\WTT-RO100-090-00-00.asm" --dest "D:\\WTT\\WTT-1300\\3D DESIGN" --new-name WTT-1300-RO-000-00
        [--rename-subs] [--title "WTT-1300 RO 100 KLD - CLIENT"]

How it works:
1. Copies the whole source folder (Solid Edge resolves links by looking in the
   assembly's own folder first, so a folder copy keeps every link working).
   Backup/trash sub-folders and *.selock are skipped.
2. Opens the copied top assembly in Solid Edge and SaveAs under the new name
   (the original-name copy is then deleted), sets Title/Subject/Project.
3. With --rename-subs, sub-assemblies named like the old prefix
   (WTT-RO100-090-01-00.asm) are renamed to the new prefix through the
   Solid Edge Revision Manager (Design Manager) automation so parent links are
   updated.  If Revision Manager automation refuses, the originals are kept
   and a warning is printed.
"""
import argparse
import os
import re
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import se_common as se  # noqa: E402

SKIP = re.compile(r"(back ?up|\btrash|\bsev\b|rev-?0\d|\bold\b)", re.IGNORECASE)


def copy_folder(src_dir, dest_dir):
    os.makedirs(dest_dir, exist_ok=True)
    n = 0
    for root, dirs, files in os.walk(src_dir):
        dirs[:] = [d for d in dirs if not SKIP.search(d)]
        rel = os.path.relpath(root, src_dir)
        out = os.path.join(dest_dir, rel) if rel != "." else dest_dir
        os.makedirs(out, exist_ok=True)
        for f in files:
            if f.lower().endswith((".selock", ".log", ".bak", ".tmp")) or f.lower() == "thumbs.db" or f.startswith("~$"):
                continue
            try:
                shutil.copy2(os.path.join(root, f), os.path.join(out, f))
                n += 1
            except OSError as e:
                print(f"  skip {f}: {e}")
    return n


def rename_subs_with_revmgr(top_asm, old_prefix, new_prefix):
    import win32com.client
    rm = win32com.client.Dispatch("RevisionManager.Application")
    try:
        rm.DisplayAlerts = False
    except Exception:
        pass
    doc = rm.Open(top_asm)
    renamed = []
    try:
        links = doc.LinkedDocuments
        for i in range(1, links.Count + 1):
            ld = links.Item(i)
            full = ld.FullName
            base = os.path.basename(full)
            if base.upper().startswith(old_prefix.upper()):
                new_name = os.path.join(os.path.dirname(full), new_prefix + base[len(old_prefix):])
                try:
                    ld.Rename(new_name)
                    renamed.append((full, new_name))
                except Exception as e:
                    print(f"  rename refused for {base}: {e}")
        doc.SaveAllLinks()
    finally:
        try:
            doc.Close()
        except Exception:
            pass
        try:
            rm.Quit()
        except Exception:
            pass
    return renamed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source_asm")
    ap.add_argument("--dest", required=True)
    ap.add_argument("--new-name", required=True, help="new top assembly name without extension, e.g. WTT-1300-RO-000-00")
    ap.add_argument("--title")
    ap.add_argument("--project")
    ap.add_argument("--rename-subs", action="store_true")
    a = ap.parse_args()
    src = se.share_path(a.source_asm)
    src_dir = os.path.dirname(src)
    print(f"copying {src_dir} -> {a.dest}")
    n = copy_folder(src_dir, a.dest)
    print(f"  {n} files copied")
    copied_top = os.path.join(a.dest, os.path.basename(src))
    new_top = os.path.join(a.dest, a.new_name + ".asm")
    se.connect()
    try:
        doc, secs = se.open_doc(copied_top, readonly=False)
        try:
            se.set_summary(doc, title=a.title or a.new_name, subject=a.project or "")
            se.set_custom(doc, PROJECT=a.project or "", SOURCE=src)
            doc.SaveAs(new_top)
            print(f"  top assembly saved as {new_top} (opened in {secs}s)")
        finally:
            doc.Close(False)
    finally:
        se.quit_app()
    if os.path.abspath(copied_top) != os.path.abspath(new_top):
        for ext in (".asm", ".cfg", ".asm.manifest"):
            p = os.path.join(a.dest, os.path.splitext(os.path.basename(src))[0] + ext)
            if os.path.exists(p) and ext != ".asm":
                os.remove(p)
        try:
            os.remove(copied_top)
        except OSError:
            pass
    if a.rename_subs:
        old_prefix = re.sub(r"-00-00$|-000$|-000-00$", "", os.path.splitext(os.path.basename(src))[0])
        new_prefix = re.sub(r"-00-00$|-000$|-000-00$", "", a.new_name)
        print(f"renaming sub-assemblies {old_prefix}* -> {new_prefix}* via Revision Manager")
        try:
            renamed = rename_subs_with_revmgr(new_top, old_prefix, new_prefix)
            for o, nn in renamed:
                print(f"  {os.path.basename(o)} -> {os.path.basename(nn)}")
            if not renamed:
                print("  nothing renamed (no matching sub-assemblies or API refused); originals kept")
        except Exception as e:
            print(f"  Revision Manager automation failed: {e}; sub-assemblies keep their original names")
    print(f"done: {new_top}")


if __name__ == "__main__":
    main()
