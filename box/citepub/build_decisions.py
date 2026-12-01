#!/opt/banksy/lex/venv/bin/python
# -*- coding: utf-8 -*-
"""build_decisions.py - the data behind cite.nota.lawyer/decisions (Nov 30 2026).

Finds decisions in the library where a court says a filing cited cases or quotations that do not exist (fake / nonexistent /
fictitious / hallucinated citations, alongside AI or sanctions language), pulls the court's own paragraphs about it, and runs
every citation in those paragraphs through cite_check.py. Nothing is published automatically: only decisions whose id is in
decisions_approved.txt go into ui/decisions.json (served by citepub); every other candidate goes to decisions_pending.json for
review. The pages quote the court; they never say on their own authority that a citation is fake.
  build_decisions.py            refresh pending + published
  build_decisions.py --list     print pending candidates with their excerpts (for review)"""
import sys, re, json, os, datetime as dt
sys.path.insert(0, "/opt/banksy/lex"); import cite_check as C, lex_ask as L
HERE = "/opt/banksy/lex/citepub"
OUT, PENDING, APPROVED = HERE + "/ui/decisions.json", HERE + "/decisions_pending.json", HERE + "/decisions_approved.txt"
FAKE = r"(?:non-?existent|fictitious|fabricated|fake|bogus|hallucinat\w*|made-up|phantom)"
KIND = r"(?:cases?|citations?|authorit\w+|decisions?|opinions?|quotations?|quotes)"
PH = re.compile(FAKE + r"(?:\s+[a-z]+)?\s+" + KIND, re.I)
AI = re.compile(r"artificial intelligence|generative|ChatGPT|\bAI\b|large language|hallucinat|Rule 11|sanction", re.I)
COURTS = {"ny": "New York Court of Appeals", "nyappdiv": "Appellate Division", "ca2": "U.S. Court of Appeals for the Second Circuit",
          "nysd": "S.D.N.Y.", "nyed": "E.D.N.Y.", "nynd": "N.D.N.Y.", "nywd": "W.D.N.Y.", "nysupct": "New York Supreme Court"}

def court_name(cid):
    if cid in COURTS: return COURTS[cid]
    if cid.startswith("nysupct"): return "New York Supreme Court" + ({"kings": ", Kings County", "newyork": ", New York County", "nss": ", Nassau County"}.get(cid[7:], ""))
    return (L.COURT.get(cid, cid) if hasattr(L, "COURT") else cid)

def slugify(name, date):
    s = re.sub(r"[^a-z0-9]+", "-", re.sub(r"\bv\.?\b", "v", name.lower()))[:70].strip("-")
    return "%s-%s" % (s, str(date)[:4])

def excerpts(text):
    """The court's own sentences around each place it talks about fake / nonexistent citations: from two sentences
    before the phrase to about 700 characters after it, cut at sentence ends; overlapping windows are merged."""
    t = re.sub(r"\s+", " ", re.sub(r"\s?\*\d+\b", "", C.clean(text or "")))
    spans = []
    for m in PH.finditer(t):
        a = m.start()
        for _ in range(3):
            p = max(t.rfind(". ", 0, a - 1), t.rfind(".” ", 0, a - 1), t.rfind(".) ", 0, a - 1))
            if p < 0 or m.start() - p > 700: break
            a = p
        a = 0 if a == m.start() and m.start() < 200 else (a + 2 if a != m.start() else max(0, m.start() - 300))
        e = t.find(". ", m.end() + 500); e = len(t) if e < 0 or e - m.end() > 1100 else e + 1
        if spans and a <= spans[-1][1]: spans[-1] = (spans[-1][0], max(e, spans[-1][1]))
        else: spans.append((a, e))
    return [("… " if a else "") + t[a:e].strip() + (" …" if e < len(t) else "") for a, e in spans[:3]]

def checks(conn, parts):
    res = C.run("\n\n".join(parts), conn); rows = []
    for c in res["citations"]:
        if c["kind"] not in ("case", "short", "slip", "wl"): continue
        rows.append({"cite": c["cite"], "name": c.get("name") or "", "status": C.LABEL.get(c["status"], c["status"]),
                     "code": c["status"], "note": (c.get("notes") or [""])[0][:300]})
    return rows

def candidates(conn):
    rx = FAKE + r"(\s+[a-z]+)?\s+" + KIND
    rows = conn.execute("select id, case_name, court_id, decision_date, source_url, text_plain from opinions where decision_date >= '2023-01-01' "
                        "and text_plain ~* %s order by decision_date desc", (rx,)).fetchall()
    return [r for r in rows if AI.search(r[5] or "")]

def build(list_only=False):
    conn = L.db(); approved = set()
    try: approved = {l.split("#")[0].strip() for l in open(APPROVED) if l.split("#")[0].strip()}
    except FileNotFoundError: pass
    pub, pend = [], []
    rows = candidates(conn); have = {str(r[0]) for r in rows}
    extra = [i for i in approved if i not in have]                       # approved by hand even without AI / sanctions wording
    if extra:
        rows += conn.execute("select id, case_name, court_id, decision_date, source_url, text_plain from opinions where id::text = any(%s)", (extra,)).fetchall()
    for oid, name, cid, date, url, text in rows:
        parts = excerpts(text)
        if not parts: continue
        d = {"id": str(oid), "slug": slugify(name, date), "case_name": name, "court": court_name(cid), "court_id": cid,
             "date": str(date), "url": url or "", "excerpts": parts}
        if str(oid) in approved: d["checks"] = checks(conn, parts); pub.append(d)
        else: pend.append(d)
    stamp = dt.date.today().isoformat()
    if list_only:
        for d in pend:
            print("\n=== %s | %s | %s | %s\n%s" % (d["id"], d["date"], d["court"], d["case_name"], "\n---\n".join(x[:900] for x in d["excerpts"])))
        return
    json.dump({"checked": stamp, "decisions": pub}, open(OUT + ".tmp", "w"), indent=1, ensure_ascii=False); os.replace(OUT + ".tmp", OUT)
    json.dump({"built": stamp, "pending": [{k: d[k] for k in ("id", "date", "court", "case_name", "url")} for d in pend]}, open(PENDING, "w"), indent=1)
    print("%s decisions: %d published, %d pending review" % (stamp, len(pub), len(pend)))

if __name__ == "__main__":
    build("--list" in sys.argv)
