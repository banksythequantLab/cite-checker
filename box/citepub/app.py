# -*- coding: utf-8 -*-
"""citepub - the public face of the box's citation checker (cite.nota.lawyer).

One engine: /opt/banksy/lex/cite_check.py, the same code behind LEX > CITES on the panel (Lex library first,
then the nationwide CourtListener index in lex/national). This file only adds what a public page needs:
the web page, file upload parsing, per-address rate limits, size caps, and a translation of the checker's
result into the page's cards. It holds no matter data and is started by systemd with the rest of
/opt/banksy hidden from it (see citepub.service)."""
import os, sys, threading

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse

HERE = os.path.dirname(os.path.abspath(__file__))
LEX_DIR = os.environ.get("LEX_DIR", "/opt/banksy/lex")
sys.path.insert(0, HERE); sys.path.insert(0, LEX_DIR)
import extract_file, ratelimit, support, mailreply  # noqa: E402
import cite_check as CC                 # noqa: E402

MAX_CHARS = int(os.environ.get("CITEPUB_MAX_CHARS", 300_000))
MAX_CITES = int(os.environ.get("CITEPUB_MAX_CITES", 250))
_slots = threading.BoundedSemaphore(int(os.environ.get("CITEPUB_CONCURRENCY", 2)))
SUPPORT_MAX = int(os.environ.get("CITEPUB_SUPPORT_MAX", 6))            # model passes per check
SUPPORT_SECS = int(os.environ.get("CITEPUB_SUPPORT_SECS", 75))         # total time for them
ratelimit.LIMITS["/api/email"] = (int(os.environ.get("RL_EMAIL_MIN", 20)), int(os.environ.get("RL_EMAIL_DAY", 400)))          # per relay address
ratelimit.LIMITS["/mail-sender"] = (int(os.environ.get("RL_SENDER_MIN", 2)), int(os.environ.get("RL_SENDER_DAY", 20)))      # per sender
ratelimit.LIMITS["/support"] = (int(os.environ.get("RL_SUPPORT_MIN", 2)), int(os.environ.get("RL_SUPPORT_DAY", 20)))
_model = threading.Lock()                                              # one model call at a time: the box's GPU has other jobs

app = FastAPI(title="Legal Cite Checker", docs_url=None, redoc_url=None, openapi_url=None)

# ---- usage tally: daily counts only. No brief text, no addresses, nothing that identifies a visitor. ----------
USAGE = os.path.join(os.environ.get("STATE_DIRECTORY", "/tmp"), "usage.json")
_ulock = threading.Lock()


def _count(what: str, n: int = 1, referrer: str = ""):
    import datetime, json, urllib.parse
    try:
        with _ulock:
            try: data = json.load(open(USAGE))
            except Exception: data = {}
            day = data.setdefault(datetime.date.today().isoformat(), {})
            day[what] = day.get(what, 0) + n
            host = urllib.parse.urlparse(referrer).hostname if referrer else None
            if host and not host.endswith("nota.lawyer"):
                ref = day.setdefault("from", {}); ref[host[:60]] = ref.get(host[:60], 0) + 1
            tmp = USAGE + ".tmp"; json.dump(data, open(tmp, "w"), indent=1); os.replace(tmp, USAGE)
    except Exception:
        pass                                    # counting must never break a check


def _robot(request: Request) -> bool:
    ua = (request.headers.get("user-agent") or "").lower()
    return (not ua) or any(x in ua for x in ("cite-uptime", "curl/", "python", "bot", "spider", "crawl", "monitor", "scan"))


def _db():
    """Lex connection for one check: read-only, with a ceiling on any single statement."""
    if CC.LX is None:
        return None
    cred = os.environ.get("CITEPUB_DB_ENV")          # systemd LoadCredential path; falls back to lex_ask's own
    if cred:
        CC.LX.SECRETS = cred
    conn = CC.LX.db()
    conn.execute("set default_transaction_read_only = on")
    return conn


@app.middleware("http")
async def _rate_limit(request: Request, call_next):
    if request.method == "POST":
        ip = ratelimit.client_ip(request.headers, request.client.host if request.client else "?")
        cf = request.headers.get("cf-connecting-ip")            # behind a Cloudflare tunnel this is the visitor
        ok, why = ratelimit.check(request.url.path, cf or ip)
        if not ok:
            return JSONResponse({"ok": False, "detail": why}, status_code=429, headers={"Retry-After": "60"})
    return await call_next(request)


@app.get("/")
def index(request: Request):
    _count("robot_visits" if _robot(request) else "visits", referrer=request.headers.get("referer") or "")
    return FileResponse(os.path.join(HERE, "ui", "index.html"), headers={"Cache-Control": "no-cache"})


@app.get("/og.png")
def og():
    return FileResponse(os.path.join(HERE, "ui", "og.png"), media_type="image/png",
                        headers={"Cache-Control": "public, max-age=86400"})



# ---- weekly email test (Dec 1 2026): the box mails check@nota.lawyer with a fresh nonce; seeing it here proves Cloudflare
# Email Routing -> cite-mail Worker -> this endpoint still work. Only the nonce's arrival time is kept, nothing else.
PROBE_NONCE = os.path.join(HERE, "state", "probe.nonce")
PROBE_SEEN = os.path.join(os.environ.get("STATE_DIRECTORY", "/tmp"), "probe_seen.json")

def _probe_seen(msg):
    import json, hashlib, datetime, hmac
    got = (msg.get("X-Cite-Probe") or "").strip()
    if not got: return
    try: want = open(PROBE_NONCE).read().strip()
    except Exception: return
    if want and hmac.compare_digest(got, want):
        try:
            json.dump({"h": hashlib.sha256(want.encode()).hexdigest()[:16],
                       "at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")}, open(PROBE_SEEN, "w"))
        except Exception: pass

def _probe_state():
    import json
    try: return json.load(open(PROBE_SEEN))
    except Exception: return None

@app.get("/api/health")
def health():
    nat = CC.NAT.stats() if getattr(CC, "NAT", None) else {"available": False}
    lex = False
    try:
        conn = _db()
        if conn is not None:
            conn.execute("select 1").fetchone(); conn.close(); lex = True
    except Exception:
        lex = False
    return {"ok": bool(lex or nat.get("available")), "engine": "box", "lex": lex, "national": nat, "email_probe": _probe_state()}


@app.post("/api/extract")
async def extract(file: UploadFile = File(...)):
    data = await file.read(extract_file.MAX_UPLOAD + 1)
    try:
        text = extract_file.extract(file.filename or "", data)
    except extract_file.ExtractError as e:
        raise HTTPException(400, str(e))
    _count("uploads")
    return {"ok": True, "filename": file.filename, "chars": len(text), "text": text}


STATUS = {"mismatch": "WRONG_CASE", "not_found": "NOT_FOUND", "repealed": "REPEALED", "not_covered": "NOT_COVERED",
          "short": "SHORT_CITE", "error": "ERROR"}


def _card(c: dict) -> dict:
    quotes = [{"quote": q.get("quote", ""), "state": q.get("result"), "verified": q.get("result") == "exact",
               "detail": q.get("detail") or ""} for q in c.get("quotes") or []]
    s = c.get("status")
    if s == "verified":
        status = "VERIFIED" if (quotes or c.get("kind") != "case") else "UNQUOTED"
    elif s == "check":
        # MISQUOTE only when the case's own text was searched; a quote missing from citing opinions alone is a CHECK
        status = "MISQUOTE" if (c.get("has_text") and any(q["state"] == "missing" for q in quotes)) else "CHECK"
    else:
        status = STATUS.get(s, "CHECK")
    out = {"citation": c.get("cite", ""), "case_name_in_brief": c.get("name") or ("" if c.get("kind") == "case" else c.get("kind", "")),
           "status": status, "kind": c.get("kind"), "notes": list(c.get("notes") or []), "quotes": quotes}
    nat, found = c.get("national"), c.get("found")
    if nat:
        out.update(source="CourtListener", cl_case_name="%s (%s)" % (nat["case_name"], nat.get("date") or "no date"), cl_url=nat.get("url"))
    elif isinstance(found, dict) and found.get("case_name"):
        tail = ", ".join(str(x) for x in (found.get("court"), found.get("date")) if x)
        out.update(source="NY library", cl_case_name=found["case_name"] + (" — " + tail if tail else ""), cl_url=None)
    elif isinstance(found, dict) and found:                      # statutes / slip opinions: show what the library holds
        out.update(source="NY library", cl_case_name="; ".join(str(v) for v in found.values() if v and not isinstance(v, (dict, list)))[:200], cl_url=None)
    return out


def _opinion_for(c: dict):
    """Text of the cited case from the nationwide store, when the case can be pinned to one cluster."""
    nat = getattr(CC, "NAT", None)
    if not (nat and nat.available()) or c.get("kind") != "case": return None
    import re
    m = re.search(r"/opinion/(\d+)/", (c.get("national") or {}).get("url") or "")
    if m: return nat.text(int(m.group(1)))
    try: forms = CC.REP_BY[CC._norm_rep(c.get("reporter") or "")][1]
    except KeyError: return None
    hits = [h for h in nat.lookup(c.get("vol"), forms, c.get("page")) if c.get("name") and CC._nat_sim(c["name"], h) >= 0.7]
    return nat.text(hits[0]["id"]) if len(hits) == 1 else None


def _support(text: str, raw: list, cards: list, who: str) -> str:
    """Model-proposed supporting passages for unquoted, verified cases. Returns a note for the page ('' = nothing to say)."""
    todo = [(c, k) for c, k in zip(raw, cards) if k["status"] == "UNQUOTED"]
    if not todo: return ""
    ok, why = ratelimit.check("/support", who)
    if not ok: return "Supporting passages skipped: " + why.replace("rate limit: ", "limit of ")
    import time
    t0 = time.time(); clean = CC.clean(text); done = 0
    for c, k in todo[:SUPPORT_MAX]:
        if time.time() - t0 > SUPPORT_SECS: break
        try:
            op = _opinion_for(c)
            if not op: k["support"] = {"passage": {"verified": False}, "note": "the opinion's text is not in the nationwide store"}; continue
            i = clean.find(c.get("cite") or "\0"); ctx = clean[max(0, i - 500):i + len(c.get("cite") or "")] if i >= 0 else (c.get("name") or "")
            with _model: k["support"] = support.find(CC.LX.post, CC.LX.CHAT, CC.qnorm, ctx, CC._nat_clean(op), timeout=max(10, int(SUPPORT_SECS - (time.time() - t0))))
            done += 1
        except Exception as e:
            k["support"] = {"error": str(e)[:120]}
    left = len(todo) - done
    return ("Supporting passages were proposed for %d of %d unquoted citations (limit per check: %d)." % (done, len(todo), SUPPORT_MAX)) if left else ""


@app.post("/api/check")
def check(request: Request, text: str = Form(...), find_support: int = Form(0), demo: int = Form(0)):
    if len(text) > MAX_CHARS:
        raise HTTPException(413, "that is %d characters; the limit here is %d" % (len(text), MAX_CHARS))
    if len(CC.scan(text)[1]) > MAX_CITES:
        raise HTTPException(413, "more than %d citations in one document; split it and check the parts" % MAX_CITES)
    if not _slots.acquire(timeout=45):
        return JSONResponse({"ok": False, "detail": "busy checking other briefs; try again in a minute"}, status_code=503,
                            headers={"Retry-After": "60"})
    conn = None
    try:
        conn = _db()
        res = CC.run(text, conn)
    except Exception as e:
        return JSONResponse({"ok": False, "detail": "the check failed: %s" % str(e)[:160]}, status_code=500)
    finally:
        _slots.release()
        try:
            if conn is not None: conn.close()
        except Exception:
            pass
    cards = [_card(c) for c in res["citations"]]
    if _robot(request): _count("robot_checks")
    elif demo: _count("demo_runs")                    # the one-click demo brief, kept apart from real checks
    else: _count("checks"); _count("citations", len(cards))
    support_note = ""
    if find_support:
        who = request.headers.get("cf-connecting-ip") or ratelimit.client_ip(request.headers, request.client.host if request.client else "?")
        support_note = _support(text, res["citations"], cards, who)
        _count("passage_requests")
    counts = {}
    for c in cards:
        counts[c["status"]] = counts.get(c["status"], 0) + 1
    return {"ok": True, "citations": cards, "counts": counts, "limits": (res.get("limits", "") + (" " + support_note if support_note else "")).strip(),
            "note": "Two local libraries decide: the New York / Second Circuit library and CourtListener's nationwide index. "
                    "Quotes are string matches against the opinion text. A human reviews every flag."}


@app.post("/api/email")
async def email_check(request: Request):
    """Raw MIME from the check@nota.lawyer Email Worker -> raw MIME reply (200), or 204 = send nothing.
    Nothing here is stored: not the brief, not the address, not the result."""
    from fastapi.responses import Response
    raw = await request.body()
    if len(raw) > 16 * 1024 * 1024: return Response(status_code=204)
    msg = mailreply.parse(raw)
    _probe_seen(msg)
    sender = mailreply.sender_of(msg, request.headers.get("x-mail-from") or "")
    if mailreply.skip_reason(msg, sender): return Response(status_code=204)
    def reply(text, html_body=None):
        return Response(mailreply.compose(msg, sender, text, html_body), media_type="message/rfc822")
    ok, why = ratelimit.check("/mail-sender", sender.lower())
    if not ok:
        return reply("Not checked: %s. Please wait and send it again, or use https://cite.nota.lawyer/" % why.replace("rate limit: ", "limit of ").replace("address", "sender"))
    name, data = mailreply.document(msg)
    try:
        if name:
            text, what = extract_file.extract(name, data), name
        else:
            text, what = mailreply.body_text(msg), "the text of your email"
    except extract_file.ExtractError as e:
        return reply("Could not read %s: %s.\n\n%s" % (name, e, mailreply.HOWTO))
    if len(text) > MAX_CHARS:
        return reply("Not checked: %s is %d characters; the limit is %d. Split it and send the parts.\n\n%s" % (what, len(text), MAX_CHARS, mailreply.HOWTO))
    n = len(CC.scan(text)[1])
    if n == 0:
        return reply("No legal citations were found in %s.\n\n%s" % (what, mailreply.HOWTO))
    if n > MAX_CITES:
        return reply("Not checked: more than %d citations in one document. Split it and send the parts.\n\n%s" % (MAX_CITES, mailreply.HOWTO))
    import asyncio
    def _run():
        if not _slots.acquire(timeout=120): return None
        conn = None
        try:
            conn = _db(); return CC.run(text, conn)
        finally:
            _slots.release()
            try:
                if conn is not None: conn.close()
            except Exception: pass
    try:
        res = await asyncio.get_running_loop().run_in_executor(None, _run)
    except Exception as e:
        return reply("The check failed on our side (%s). Please try again later or use https://cite.nota.lawyer/" % str(e)[:120])
    if res is None:
        return reply("The checker was busy with other briefs. Please send it again in a few minutes.")
    cards = [_card(c) for c in res["citations"]]
    _count("email_checks"); _count("citations", len(cards))
    return reply(*mailreply.report(cards, what, res.get("limits", "")))


# ---- /decisions: court decisions about fake citations (data: ui/decisions.json, built by build_decisions.py) ----------
import html as _h, json as _j
from fastapi.responses import HTMLResponse, Response as _Resp
_DEC = os.path.join(HERE, "ui", "decisions.json")
_CSS = """:root{--bg:#0b0d11;--panel:#12151c;--line:#242a36;--ink:#e9edf3;--dim:#8a93a6;--accent:#5b9cff;--bad:#f0544f;--badbg:#24100f;--badline:#53241f;color-scheme:dark}
@media (prefers-color-scheme: light){:root{--bg:#f6f7fa;--panel:#fff;--line:#d9dee8;--ink:#15181f;--dim:#5b6472;--accent:#2563eb;--bad:#dc2626;--badbg:#fef2f2;--badline:#fca5a5;color-scheme:light}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",Inter,sans-serif}
header{padding:14px 20px;border-bottom:1px solid var(--line);background:var(--panel)}header a{color:var(--ink);text-decoration:none;font-weight:700;letter-spacing:.08em;text-transform:uppercase;font-size:13px}
main{max-width:860px;margin:0 auto;padding:22px 16px 60px}h1{font-size:24px;line-height:1.25;margin:6px 0 6px}h2{font-size:16px;margin:26px 0 8px}
.meta{color:var(--dim);font-size:13.5px}a{color:var(--accent)}blockquote{margin:14px 0;padding:12px 16px;background:var(--panel);border:1px solid var(--line);border-left:3px solid var(--accent);border-radius:8px;font-family:Georgia,serif;font-size:15.5px}
.item{padding:12px 0;border-bottom:1px solid var(--line)}.item a{font-weight:600;text-decoration:none}.nf{display:inline-block;font:700 10.5px/1 ui-monospace,Menlo,monospace;padding:4px 7px;border-radius:4px;color:var(--bad);background:var(--badbg);border:1px solid var(--badline);margin-right:8px}
.cta{display:inline-block;margin-top:18px;padding:10px 16px;border-radius:8px;background:var(--accent);color:#fff;text-decoration:none;font-weight:600}.note{color:var(--dim);font-size:13px;margin-top:26px}"""

def _decisions():
    try: return _j.load(open(_DEC))
    except Exception: return {"checked": "", "decisions": []}

def _page(title, desc, body, canon):
    e = _h.escape
    return HTMLResponse("<!doctype html><html lang=en><head><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
                        "<title>%s</title><meta name=description content=\"%s\"><link rel=canonical href=\"https://cite.nota.lawyer%s\"><style>%s</style></head>"
                        "<body><header><a href='/'>Legal Cite Checker</a></header><main>%s</main></body></html>" % (e(title), e(desc), canon, _CSS, body),
                        headers={"Cache-Control": "public, max-age=3600"})

_NOTE = ("<p class=note>The passages are the court's own words from the published opinion. Read the full opinion before relying on any summary here. "
         "Nothing on this page is legal advice.</p>")

@app.get("/decisions")
def decisions_index():
    d = _decisions(); e = _h.escape; rows = []
    for x in sorted(d["decisions"], key=lambda x: x["date"], reverse=True):
        rows.append("<div class=item><a href='/decisions/%s'>%s</a><div class=meta>%s · %s</div></div>" % (e(x["slug"]), e(x["case_name"]), e(x["court"]), e(x["date"])))
    body = ("<h1>Courts on fake citations</h1><p class=meta>%d decisions from New York state and federal courts in which the court addressed "
            "nonexistent cases, fabricated quotations or hallucinated citations in a filing. Each page quotes the court.</p>%s"
            "<a class=cta href='/'>Check your own brief</a>%s") % (len(d["decisions"]), "".join(rows), _NOTE)
    return _page("Courts on fake citations - Legal Cite Checker", "New York decisions in which courts addressed fake, nonexistent or AI-hallucinated citations, in the courts' own words.", body, "/decisions")

@app.get("/decisions/{slug}")
def decisions_page(slug: str):
    d = _decisions(); e = _h.escape
    x = next((x for x in d["decisions"] if x["slug"] == slug), None)
    if not x: raise HTTPException(404, "no such decision")
    quotes = "".join("<blockquote>%s</blockquote>" % e(q) for q in x["excerpts"])
    nf = [c for c in x.get("checks", []) if c.get("code") == "not_found"]
    nfh = ("<h2>Citations in this passage the checker could not find</h2>" + "".join(
        "<div class=item><span class=nf>NOT FOUND</span>%s%s<div class=meta>%s</div></div>" % (e(c["name"] + ", ") if c.get("name") else "", e(c["cite"]), e(c.get("note") or ""))
        for c in nf) + "<p class=meta>Checked %s against the New York and Second Circuit library and CourtListener's nationwide index.</p>" % e(d.get("checked") or "")) if nf else ""
    link = ("<p><a href='%s' rel=nofollow>Read the full opinion</a></p>" % e(x["url"])) if x.get("url") else ""
    body = ("<p class=meta><a href='/decisions'>Courts on fake citations</a></p><h1>%s</h1><p class=meta>%s · decided %s</p>"
            "<h2>What the court said</h2>%s%s%s<a class=cta href='/'>Check your own brief before you file</a>%s") % (
        e(x["case_name"]), e(x["court"]), e(x["date"]), quotes, link, nfh, _NOTE)
    desc = "%s (%s, %s): the court's own words on fake or nonexistent citations in a filing." % (x["case_name"][:90], x["court"], x["date"])
    return _page("%s - fake citations" % x["case_name"][:80], desc, body, "/decisions/" + x["slug"])

@app.get("/sitemap.xml")
def sitemap():
    d = _decisions(); urls = ["https://cite.nota.lawyer/", "https://cite.nota.lawyer/decisions"] + ["https://cite.nota.lawyer/decisions/" + x["slug"] for x in d["decisions"]]
    xml = '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + "".join("<url><loc>%s</loc></url>" % _h.escape(u) for u in urls) + "</urlset>"
    return _Resp(xml, media_type="application/xml")


# ---- Word add-in files (ui/word): the task pane calls /api/check on this same origin ----------------------------------
_WORD = {"taskpane.html": "text/html", "manifest.xml": "application/xml", "icon-16.png": "image/png", "icon-32.png": "image/png",
         "icon-64.png": "image/png", "icon-80.png": "image/png"}

@app.get("/word/{name}")
def word_file(name: str):
    if name not in _WORD: raise HTTPException(404, "not found")
    hdr = {"Cache-Control": "no-cache"}
    if name == "manifest.xml": hdr["Content-Disposition"] = 'attachment; filename="legal-cite-checker-manifest.xml"'
    return FileResponse(os.path.join(HERE, "ui", "word", name), media_type=_WORD[name], headers=hdr)
