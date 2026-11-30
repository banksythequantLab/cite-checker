#!/opt/banksy/lex/venv/bin/python
# -*- coding: utf-8 -*-
"""cl_live.py - live CourtListener citation lookup for citations newer than the nationwide snapshot.

The nationwide index (national/cl.db) is rebuilt quarterly, so a federal decision from after the snapshot date shows
NOT FOUND until the next refresh. cite_check.py asks this service, only for those citations, whether CourtListener
has the citation today. The public page (citepub) is sandboxed with no internet; it may reach this service on localhost.

  GET http://127.0.0.1:8125/lookup?vol=12&rep=F.4th&page=345[&name=Smith v. Jones&after=2026-09-30]  ->
      {"state": "found"|"not_found"|"ambiguous"|"name_only"|"unavailable", "clusters": [{"case_name","date","url","citations"}], "cached": bool, "why": ""}
  Recent decisions often get their reporter citation in CourtListener weeks after the decision. So when the citation
  is not found and a case name is given, a second request searches decisions filed after `after` by that name; a hit
  comes back as "name_only" (the case exists; the citation is not attached to it yet).
  GET /health -> {"ok": true, "used_today": n, "daily": n}

Limits: DAILY lookups per day (default 15; the New York update keeps its own budget of 105, together under
CourtListener's 125/day). Answers are cached (found: 90 days, not found: 3 days), so a citation is looked up once.
On HTTP 429 the service stops asking until the time CourtListener gives. The API token is read from the same env file
the New York update uses and is never logged or returned."""
import json, os, re, sqlite3, threading, time, urllib.parse, urllib.request, urllib.error, datetime as dt
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("CL_LIVE_PORT", 8125)); DAILY = int(os.environ.get("CL_LIVE_DAILY", 15))
DB = "/opt/banksy/lex/national/live_cache.db"; STATE = "/opt/banksy/lex/national/live_state.json"
ENV = "/opt/banksy/secrets/courtlistener.env"; URL = "https://www.courtlistener.com/api/rest/v4/citation-lookup/"
TTL = {"found": 90 * 86400, "ambiguous": 90 * 86400, "not_found": 3 * 86400, "name_only": 3 * 86400}
LOCK = threading.Lock()

def _token():
    for ln in open(ENV):
        ln = ln.strip()
        if ln.startswith("COURTLISTENER_API_TOKEN") and "=" in ln: return ln.split("=", 1)[1].strip().strip('"').strip("'")
    raise RuntimeError("no token")

def _db():
    c = sqlite3.connect(DB, timeout=10); c.execute("create table if not exists cache(k text primary key, ts real, state text, body text)"); return c

def _state():
    try: s = json.load(open(STATE))
    except Exception: s = {}
    if s.get("day") != dt.date.today().isoformat(): s.update(day=dt.date.today().isoformat(), used=0)
    return s

def _save(s):
    tmp = STATE + ".tmp"; json.dump(s, open(tmp, "w")); os.replace(tmp, STATE)

SEARCH = "https://www.courtlistener.com/api/rest/v4/search/"
STOP = {"v", "vs", "inc", "llc", "corp", "co", "ltd", "the", "of", "and", "a", "an", "in", "re", "et", "al", "matter", "people", "state", "united", "states"}

def _get(url, data=None):
    req = urllib.request.Request(url, data=data, headers={"Authorization": "Token " + _token(), "User-Agent": "lex-box-citecheck/0.1 (banksyai)"})
    with urllib.request.urlopen(req, timeout=20) as r: return json.load(r)

def _name_search(name, after):
    words = [w for w in re.findall(r"[A-Za-z][A-Za-z'-]+", name) if w.lower() not in STOP and len(w) > 2][:4]
    if not words: return []
    q = "caseName:(" + " AND ".join(words) + ")"
    res = _get(SEARCH + "?" + urllib.parse.urlencode({"type": "o", "q": q, "filed_after": after, "order_by": "score desc"}))
    return [{"case_name": x.get("caseName") or "", "date": x.get("dateFiled") or "", "url": "https://www.courtlistener.com" + (x.get("absolute_url") or ""),
             "citations": x.get("citation") or []} for x in (res.get("results") or [])[:5]]

def lookup(vol, rep, page, name="", after=""):
    key = "%s|%s|%s|%s" % (vol, re.sub(r"\s+", " ", rep).strip(), page, (name[:60] + "|" + after) if name else "")
    with LOCK:
        c = _db(); row = c.execute("select ts, state, body from cache where k=?", (key,)).fetchone()
        if row and time.time() - row[0] < TTL.get(row[1], 0):
            c.close(); return dict(json.loads(row[2]), cached=True)
        s = _state()
        if s.get("blocked_until", 0) > time.time(): c.close(); return {"state": "unavailable", "clusters": [], "cached": False, "why": "CourtListener asked us to wait"}
        if s["used"] >= DAILY: c.close(); return {"state": "unavailable", "clusters": [], "cached": False, "why": "daily lookup limit reached"}
        s["used"] += 1; _save(s)
        try:
            res = _get(URL, urllib.parse.urlencode({"volume": vol, "reporter": rep, "page": page}).encode())
        except urllib.error.HTTPError as e:
            if e.code == 429:
                m = re.search(r"(\d+) seconds", e.read().decode(errors="replace")); s["blocked_until"] = time.time() + (int(m.group(1)) if m else 3600); _save(s)
            c.close(); return {"state": "unavailable", "clusters": [], "cached": False, "why": "CourtListener answered HTTP %s" % e.code}
        except Exception as e:
            c.close(); return {"state": "unavailable", "clusters": [], "cached": False, "why": "no connection (%s)" % type(e).__name__}
        item = res[0] if isinstance(res, list) and res else {}
        st = item.get("status")
        clusters = [{"case_name": x.get("case_name") or x.get("case_name_full") or "", "date": x.get("date_filed") or "",
                     "url": "https://www.courtlistener.com" + (x.get("absolute_url") or "")} for x in (item.get("clusters") or [])]
        state = {200: "found", 300: "ambiguous", 404: "not_found"}.get(st)
        if not state:
            c.close(); return {"state": "unavailable", "clusters": [], "cached": False, "why": "lookup status %s" % st}
        if state == "not_found" and name and re.match(r"\d{4}-\d{2}-\d{2}$", after or "") and s["used"] < DAILY:
            s["used"] += 1; _save(s)
            try:
                hits = _name_search(name, after)
                if hits: state, clusters = "name_only", hits
            except Exception as e:                       # the citation answer still stands, but is not cached
                out = {"state": state, "clusters": clusters[:5], "why": "name search failed (%s)" % type(e).__name__}
                c.close(); return dict(out, cached=False)
        out = {"state": state, "clusters": clusters[:5], "why": ""}
        c.execute("insert or replace into cache values(?,?,?,?)", (key, time.time(), state, json.dumps(out))); c.commit(); c.close()
        return dict(out, cached=False)

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _send(self, obj, code=200):
        b = json.dumps(obj).encode(); self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        u = urllib.parse.urlparse(self.path); q = dict(urllib.parse.parse_qsl(u.query))
        if u.path == "/health":
            s = _state(); return self._send({"ok": True, "used_today": s["used"], "daily": DAILY})
        if u.path != "/lookup": return self._send({"error": "not found"}, 404)
        vol, rep, page = q.get("vol", ""), q.get("rep", ""), q.get("page", "")
        if not (vol.isdigit() and page.isdigit() and 0 < len(rep) < 40): return self._send({"error": "vol, rep, page required"}, 400)
        self._send(lookup(vol, rep, page, q.get("name", "")[:200], q.get("after", "")[:10]))

if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
