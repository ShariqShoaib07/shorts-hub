"""Remove test leftovers from output\\ (folders that are not a real lesson in any curriculum).
   python clean_output.py          shows what it would delete
   python clean_output.py --yes    deletes them (real lesson videos are never touched)"""
import shutil, sys
from pathlib import Path
from series_util import load_series

real = {l["id"] for _, ls in load_series() for l in ls}
junk = [p for p in Path("output").iterdir() if p.is_dir() and p.name not in real]
for p in junk:
    print(("deleting " if "--yes" in sys.argv else "would delete ") + p.name)
    if "--yes" in sys.argv:
        shutil.rmtree(p)
print(f"{len(junk)} test folders; {len(real)} real lessons kept." + ("" if "--yes" in sys.argv else "  Run again with --yes to delete."))
