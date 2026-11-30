#!/usr/bin/env python3
"""cite_check.py: ask the live CourtListener lookup (cl_live.py on 127.0.0.1:8125) about a citation the nationwide
snapshot cannot have yet - only when the snapshot has no case at that citation AND the brief dates the case in or after
the snapshot's year. Found with the same case name -> verified (live); found under another name -> wrong case;
not found -> stays NOT FOUND with a note that the live lookup agreed. If the service is down or out of lookups the
result is unchanged and a note says the live check was unavailable.
Usage: apply_live_lookup_patch.py [path-to-cite_check.py]"""
import sys, shutil
p = sys.argv[1] if len(sys.argv) > 1 else "/opt/banksy/lex/cite_check.py"; s = open(p, encoding="utf-8").read()
if "_live_lookup" in s: print("already patched"); raise SystemExit
def sub(a, b):
    global s; assert s.count(a) == 1, a[:70]; s = s.replace(a, b)
sub('''def national(c, forms, status, notes, own_text, support, order):''', '''def _live_lookup(vol, rep, page, name="", after=""):
    """Live CourtListener answer from cl_live.py on localhost; {'state': 'unavailable'} when it cannot be asked."""
    import json as _j, urllib.request as _u, urllib.parse as _p
    try:
        q = _p.urlencode({"vol": vol, "rep": rep, "page": page, "name": name or "", "after": after or ""})
        return _j.load(_u.urlopen("http://127.0.0.1:%s/lookup?%s" % (os.environ.get("CL_LIVE_PORT", "8125"), q), timeout=25))
    except Exception as e:
        return {"state": "unavailable", "clusters": [], "why": "live lookup service not reachable"}

def national(c, forms, status, notes, own_text, support, order):''')
sub('''            y = str(c.get("year") or "")
            if y.isdigit() and snap[:4].isdigit() and int(y) >= int(snap[:4]):
                notes.append("the draft dates this case %s, and the nationwide index is a snapshot from %s: a decision newer than that snapshot would not be in it yet" % (y, snap))
        return status, own_text, False''', '''            y = str(c.get("year") or "")
            if y.isdigit() and snap[:4].isdigit() and int(y) >= int(snap[:4]):
                lv = _live_lookup(c["vol"], next((f for f in forms if "." in f), forms[0]), c["page"], c.get("name"), snap) if c.get("name") else {"state": "skipped"}
                found = [x for x in lv.get("clusters") or [] if x.get("case_name")]
                if lv.get("state") in ("found", "ambiguous") and found:
                    sm, h = sorted(((_nat_sim(c["name"], x), x) for x in found), key=lambda x: -x[0])[0]
                    c["national"] = {"case_name": h["case_name"], "date": h["date"], "url": h["url"], "match": round(sm, 2), "live": True}
                    if sm >= 0.7:
                        notes[:] = [n for n in notes if n.startswith("subsequent history")]
                        notes.append("confirmed by a live CourtListener lookup (decided after the %s snapshot): “%s” (%s)" % (snap, h["case_name"], h["date"] or "no date"))
                        notes.append("the box does not hold this opinion's text yet, so quotations are checked only against opinions that cite it")
                        return "verified", own_text, True
                    notes.append("a live CourtListener lookup files this citation under a different case: “%s” (%s)" % (h["case_name"], h["date"] or "no date"))
                    return "mismatch", own_text, False
                if lv.get("state") == "name_only" and found:
                    sm, h = sorted(((_nat_sim(c["name"], x), x) for x in found), key=lambda x: -x[0])[0]
                    if sm >= 0.7:
                        c["national"] = {"case_name": h["case_name"], "date": h["date"], "url": h["url"], "match": round(sm, 2), "live": True}
                        notes[:] = [n for n in notes if n.startswith("subsequent history")]
                        notes.append("the case exists: CourtListener has “%s” (decided %s), but has not attached this reporter citation to it yet - confirm the volume and page in Westlaw or Lexis" % (h["case_name"], h["date"] or "no date"))
                        return "check", own_text, False
                    lv["state"] = "not_found"
                if lv.get("state") == "not_found":
                    notes.append("a live CourtListener lookup today found neither this citation nor a case by this name decided since the snapshot - recent decisions sometimes take weeks to appear, so confirm in Westlaw or Lexis")
                elif lv.get("state") == "unavailable":
                    notes.append("the draft dates this case %s, after the nationwide snapshot (%s), and the live CourtListener lookup was unavailable (%s) - confirm it by hand" % (y, snap, lv.get("why") or "no answer"))
                else:
                    notes.append("the draft dates this case %s, and the nationwide index is a snapshot from %s: a decision newer than that snapshot would not be in it yet" % (y, snap))
        return status, own_text, False''')
shutil.copy2(p, p + ".bak-live"); open(p, "w", encoding="utf-8").write(s); print("patched")
