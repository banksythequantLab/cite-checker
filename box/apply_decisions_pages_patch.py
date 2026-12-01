"""citepub: /decisions and /decisions/<slug> (Nov 30 2026) - court decisions on fake citations, from ui/decisions.json
(built by build_decisions.py from hand-approved ids). Pages show the court's own words and a link to the opinion; the only
checker output shown is citations in that passage the checker could not find. Plus /sitemap.xml. Idempotent; backup .bak-decisions."""
import shutil
P = "/opt/banksy/lex/citepub/app.py"; t = open(P).read()
if '@app.get("/decisions")' in t: print("already patched"); raise SystemExit
shutil.copy2(P, P + ".bak-decisions")
t += r'''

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
'''
open(P, "w").write(t); print("patched")
