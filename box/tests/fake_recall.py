#!/usr/bin/env python3
"""fake_recall.py - how many court-identified fake citations does the checker catch? Each line of fake_citations.tsv is run
as its own one-sentence brief. Caught = NOT FOUND, WRONG CASE or CHECK. Prints one line per citation and a RECALL total.
   fake_recall.py [-v]"""
import sys, os, json
sys.path.insert(0, "/opt/banksy/lex"); import cite_check as C, lex_ask as L
conn = L.db(); here = os.path.dirname(os.path.abspath(__file__)); caught = total = 0; out = []
for ln in open(os.path.join(here, "fake_citations.tsv"), encoding="utf-8"):
    if not ln.strip() or ln.startswith("#"): continue
    src, cite = ln.rstrip("\n").split("\t")
    r = C.run("The court should follow %s." % cite, conn)["citations"]
    st = r[0]["status"] if r else "missed (not read as a citation)"
    hit = st in ("not_found", "mismatch", "check"); caught += hit; total += 1
    out.append("%-12s %s   [%s]%s" % (st, cite, src, ("  - " + (r[0].get("notes") or [""])[0][:120]) if r and "-v" in sys.argv else ""))
print("\n".join(out)); print("RECALL %d %d" % (caught, total))
