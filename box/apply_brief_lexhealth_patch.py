#!/usr/bin/env python3
"""morning_brief.py: the box checks its own legal-research jobs every morning (Nov 28 2026).
One line when healthy (rides along). On a problem the section says PROBLEM and the brief sends even if nothing else is new:
  - no LEX_INGEST_DONE line from today's 4:10 AM New York update, or a Python traceback in it
  - New York courts behind (Derek's rule: move to CourtListener's $10/month tier after two weeks behind)
  - the citation index not updated since yesterday
  - the public citation checker (127.0.0.1:8124) not answering healthy
Real box only (not inside the unit tests' temp box); toggle 'lexhealth'.
Usage: apply_brief_lexhealth_patch.py [path-to-morning_brief.py]"""
import sys, shutil
p = sys.argv[1] if len(sys.argv) > 1 else "/opt/banksy/mailguard/morning_brief.py"; s = open(p, encoding="utf-8").read()
if "_lex_health" in s: print("already patched"); raise SystemExit
fn = r'''def _lex_health():
    """(problem: bool, lines) for the box's legal-research jobs today. Never raises."""
    import json as _j, re as _re, datetime as _d, urllib.request as _u
    today = _d.date.today(); yday = today - _d.timedelta(days=1); probs, info = [], []
    try:
        log = open("/opt/banksy/lex/cron.log", encoding="utf-8", errors="replace").read()[-400000:]
        runs = log.split("=== lex_ingest start")
        last = runs[-1] if len(runs) > 1 else ""
        utc_today = _d.datetime.now(_d.timezone.utc).date().isoformat()
        m = _re.search(r"\[(\d{4}-\d{2}-\d{2} [\d:]+)Z\] === LEX_INGEST_DONE (\{.*?\}) ===", last)
        local = lambda ts: _d.datetime.strptime(ts, "%Y-%m-%d %H:%M:%S").replace(tzinfo=_d.timezone.utc).astimezone().date()   # log stamps are UTC
        st = _re.search(r"\[(\d{4}-\d{2}-\d{2} [\d:]+)Z\] $", runs[-2]) if len(runs) > 1 else None
        started = _d.datetime.strptime(st.group(1), "%Y-%m-%d %H:%M:%S").replace(tzinfo=_d.timezone.utc) if st else None
        running = bool(started and started.astimezone().date() == today and (not m) and
                       (_d.datetime.now(_d.timezone.utc) - started).total_seconds() < 4 * 3600)
        if running:
            info.append("New York update still running (started %s ET)" % started.astimezone().strftime("%H:%M"))
        elif not m or local(m.group(1)) != today:
            probs.append("New York update: no finished run today")
        else:
            d = _j.loads(m.group(2))
            info.append("%s new decisions, newest %s, %s requests%s" % (d.get("inserted"), d.get("newest"), d.get("requests_today"),
                        "" if d.get("fetch_complete") else ", some courts left for tomorrow"))
            if d.get("behind"): probs.append("New York courts behind: %s (your rule: CourtListener's $10/month tier after two weeks)" % ", ".join(d["behind"]))
        if "Traceback" in last: probs.append("New York update: a Python error (Traceback) in today's run, see /opt/banksy/lex/cron.log")
    except Exception as e:
        probs.append("New York update: could not read its log (%s)" % str(e)[:80])
    try:
        tail = open("/opt/banksy/lex/cite_index.log", encoding="utf-8", errors="replace").read()[-3000:]
        if today.isoformat() not in tail and yday.isoformat() not in tail:
            probs.append("Citation index: not updated since before yesterday")
    except Exception:
        probs.append("Citation index: no log found")
    try:
        h = _j.load(_u.urlopen("http://127.0.0.1:8124/api/health", timeout=15))
        if not (h.get("ok") and h.get("lex") and (h.get("national") or {}).get("available")):
            probs.append("Public cite checker: not healthy (%s)" % _j.dumps(h)[:120])
    except Exception as e:
        probs.append("Public cite checker: not answering (%s)" % str(e)[:80])
    if probs: return True, probs + info
    return False, ["Legal research OK: " + "; ".join(info) if info else "Legal research OK"]

'''
a = "def _on(sec):\n"; assert s.count(a) == 1; s = s.replace(a, fn + a)
real = '(os.environ.get("BANKSY_NAS", "/opt/banksy/nas").rstrip("/") == "/opt/banksy/nas")'
a = '''    has = bool(sections) or bool(ub_line)'''
assert s.count(a) == 1
b = '''    lex_bad = False
    try:                           # Nov 28: the box checks its own legal-research jobs; a problem makes the brief send
        if _on("lexhealth") and %s:
            lex_bad, ll = _lex_health()
            if lex_bad: sections.insert(0, ("Legal research jobs - PROBLEM", ll))
            else: ride.append(("Legal research jobs", ll))
    except Exception:
        pass
''' % real + a.replace("has = bool(sections)", "has = lex_bad or bool(sections)")
s = s.replace(a, b)
shutil.copy2(p, p + ".bak-lexhealth"); open(p, "w", encoding="utf-8").write(s); print("patched")
