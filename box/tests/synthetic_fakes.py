#!/usr/bin/env python3
"""synthetic_fakes.py - the kinds of mistakes AI drafting makes, built from real citations in the library, and how often the
checker catches each. Fixed seed, so runs are comparable. Real = a citation printed with that case name in 5+ opinions.
  control      the real citation as is                      -> should be OK
  swap         a real case name with another case's cite    -> should be WRONG CASE / CHECK
  page         real name, page moved by +37                 -> should be NOT FOUND / WRONG CASE / CHECK
  volume       real name, volume moved by +3                -> same
  quote        real case + an invented quotation            -> should be CHECK (quote not found)
Prints a table and SYNTH lines.   synthetic_fakes.py [N=30] [-v]"""
import sys, os, random, re, collections
sys.path.insert(0, "/opt/banksy/lex"); import cite_check as C, lex_ask as L
conn = L.db(); N = int(next((a for a in sys.argv[1:] if a.isdigit()), "30")); rnd = random.Random(20261204)
REPS = {"AD3d": "AD3d", "NY3d": "NY3d", "NY2d": "NY2d", "F3d": "F.3d", "F4th": "F.4th", "F Supp 3d": "F. Supp. 3d", "AD2d": "AD2d", "F2d": "F.2d", "US": "U.S."}
rows = conn.execute("select rep, vol, page, name, n from cite_pairs where rep = any(%s) and n >= 5 and name_key not like '=%%' "
                    "and length(name) between 8 and 70 and name ~ ' v\\.? ' order by md5(rep || vol::text || page::text) limit 400", (list(REPS),)).fetchall()
rnd.shuffle(rows); rows = rows[:N]
def cite(r, vol=None, page=None): return "%s %s %s" % (vol or r[1], REPS[r[0]], page or r[2])
QUOTE = "the doctrine of equitable tolling applies with special force where a litigant has relied on the representations of the court clerk"
kinds = collections.OrderedDict((k, collections.Counter()) for k in ("control", "swap", "page", "volume", "quote"))
for i, r in enumerate(rows):
    other = rows[(i + 7) % len(rows)]
    briefs = {"control": "%s, %s." % (r[3], cite(r)),
              "swap": "%s, %s." % (r[3], cite(other)),
              "page": "%s, %s." % (r[3], cite(r, page=int(r[2]) + 37)),
              "volume": "%s, %s." % (r[3], cite(r, vol=int(r[1]) + 3)),
              "quote": "The rule is that \"%s.\" %s, %s." % (QUOTE, r[3], cite(r))}
    for k, b in briefs.items():
        cs = [c for c in C.run("See " + b, conn)["citations"] if c.get("kind") == "case"]
        st = cs[0]["status"] if cs else "unread"
        kinds[k][st] += 1
        if "-v" in sys.argv and ((k == "control") != (st in ("verified",))): print("  %-8s %-10s %s" % (k, st, b[:150]))
print("%-8s %5s %8s   %s" % ("kind", "n", "flagged", "statuses"))
for k, c in kinds.items():
    tot = sum(c.values()); flagged = sum(v for s, v in c.items() if s in ("not_found", "mismatch", "check"))
    print("%-8s %5d %7.0f%%   %s" % (k, tot, 100.0 * flagged / max(tot, 1), dict(c)))
    print("SYNTH %s %d %d" % (k, flagged, tot))
