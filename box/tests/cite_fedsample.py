#!/usr/bin/env python3
"""cite_fedsample.py - run the checker over real federal opinions (2d Cir., S.D.N.Y., E.D.N.Y.) whose text lives in the nationwide
CourtListener copy, and print the status totals. Every citation in a real opinion is presumed genuine, so CHECK / WRONG CASE /
NOT FOUND here are false alarms. Used by cite_regress.sh step 10.   SALT=x N=8 cite_fedsample.py [-v]"""
import sys, os, re, json
sys.path.insert(0, "/opt/banksy/lex"); import cite_check as C, lex_ask as L, cl_national as N
conn = L.db(); SALT = os.environ.get("SALT", ""); n = int(os.environ.get("N", "8")); verbose = "-v" in sys.argv
rows = conn.execute("select source_id, case_name from opinions where court_id in ('ca2','nysd','nyed') and source='courtlistener' "
                    "and decision_date between '2021-01-01' and '2025-12-31' order by md5(id::text || %s) limit 200", (SALT,)).fetchall()
tot = {}; used = 0
for sid, name in rows:
    if used >= n: break
    t = N.text(int(sid)) if str(sid).isdigit() else None
    if not t or not (6000 <= len(t) <= 40000): continue
    used += 1; r = C.run(t, conn)
    for k, v in r["counts"].items(): tot[k] = tot.get(k, 0) + v
    if verbose:
        for c in r["citations"]:
            if c["status"] in ("check", "mismatch", "not_found"):
                print("  %s | %s | %s | %s" % (c["status"], (c.get("name") or "")[:40], c["cite"][:40], (c.get("notes") or [""])[-1][:140]))
print("FEDTOTAL", json.dumps(tot), "opinions", used)
