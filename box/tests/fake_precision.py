#!/usr/bin/env python3
"""fake_precision.py - run the checker over every approved fake-citation decision and list the citations it calls
NOT FOUND / WRONG CASE. Those decisions also cite real cases (sanctions precedents); each listed citation that is not
in fake_citations.tsv is a false alarm. Prints FALSE n."""
import sys, os, re
sys.path.insert(0, "/opt/banksy/lex"); import cite_check as C, lex_ask as L
conn = L.db(); here = os.path.dirname(os.path.abspath(__file__))
fakes = [re.sub(r"\D", " ", l.split("\t")[1]).split()[:3] for l in open(os.path.join(here, "fake_citations.tsv"), encoding="utf-8") if "\t" in l and not l.startswith("#")]
ids = [l.split("#")[0].strip() for l in open("/opt/banksy/lex/citepub/decisions_approved.txt") if l.split("#")[0].strip()]
false = 0
for oid in ids:
    r = conn.execute("select case_name, text_plain from opinions where id=%s", (oid,)).fetchone()
    if not r or not r[1]: continue
    for c in C.run(r[1], conn)["citations"]:
        if c["status"] not in ("not_found", "mismatch"): continue
        nums = re.sub(r"\D", " ", c["cite"]).split()
        known = any(f[:2] == nums[:2] for f in fakes)
        false += not known
        print("%-6s %-9s | %-38s | %s, %s" % ("fake" if known else "FALSE", c["status"], r[0][:38], (c.get("name") or "")[:45], c["cite"][:40]))
print("FALSE %d" % false)
