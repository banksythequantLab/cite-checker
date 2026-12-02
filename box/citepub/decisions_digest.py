"""decisions_digest.py - new fake-citation decisions waiting for Derek's review, for the Monday Morning Brief (Dec 1 2026).
build_decisions.py (nightly 6:25) writes decisions_pending.json = every candidate not yet in decisions_approved.txt.
This lists only candidates first seen in the last N days, so ones already reviewed and left out don't repeat every week.
Approving stays manual: add the id to decisions_approved.txt (Claude can do it when Derek names the cases)."""
import json, os, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__))
PENDING = os.path.join(HERE, "decisions_pending.json")
SEEN = os.path.join(HERE, "state", "decisions_seen.json")

def lines(days=7, now=None, pending=PENDING, seen_path=SEEN):
    now = now or dt.datetime.now(dt.timezone.utc)
    try: pend = json.load(open(pending)).get("pending", [])
    except Exception: return []
    try: seen = json.load(open(seen_path))
    except Exception: seen = None
    first = seen is None                     # first run: everything already pending counts as old (it was reviewed Nov 30)
    seen = seen or {}
    for d in pend:
        seen.setdefault(str(d["id"]), "2000-01-01T00:00:00+00:00" if first else now.isoformat(timespec="seconds"))
    try:
        os.makedirs(os.path.dirname(seen_path), exist_ok=True)
        tmp = seen_path + ".tmp"; json.dump(seen, open(tmp, "w"), indent=0); os.replace(tmp, seen_path)
    except Exception: pass
    cut = (now - dt.timedelta(days=days)).isoformat(timespec="seconds")
    new = [d for d in pend if seen.get(str(d["id"]), "") >= cut]
    new.sort(key=lambda d: d.get("date") or "", reverse=True)
    out = ["%s - %s, %s  %s  [id %s]" % (d.get("case_name", "?")[:90], d.get("court", "?"), d.get("date", "?"), d.get("url", ""), d["id"]) for d in new[:15]]
    if len(new) > 15: out.append("... and %d more (build_decisions.py --list)" % (len(new) - 15))
    if out: out.append("To publish one on cite.nota.lawyer/decisions, tell Claude which (or add its id to decisions_approved.txt).")
    return out

if __name__ == "__main__":
    print("\n".join(lines()) or "nothing new")
