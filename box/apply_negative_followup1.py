p="/opt/banksy/lex/cite_check.py"; t=open(p).read()
a='''    row = conn.execute("select case_name, court_id, decision_date, text_plain from opinions where id = any(%s) order by decision_date desc limit 1", (ids,)).fetchone() if ids else None'''
b='''    row = conn.execute("select case_name, court_id, decision_date, text_plain from opinions where id = any(%s) "
                       "order by case court_id when 'ny' then 0 when 'ca2' then 1 when 'nyappdiv' then 2 else 3 end, decision_date desc limit 1", (ids,)).fetchone() if ids else None'''
a2='''    who = " (%s, %s, %s)" % (row[0], (LX.COURT.get(row[1], row[1]) if LX else row[1]), row[2]) if row else ""
    n = sum(x for _, x, _ in negs)'''
b2='''    courts = {"ny": "N.Y. Court of Appeals", "nyappdiv": "Appellate Division", "nysupct": "N.Y. Supreme Court", "ca2": "2d Cir.", "nysd": "S.D.N.Y.",
              "nyed": "E.D.N.Y.", "nynd": "N.D.N.Y.", "nywd": "W.D.N.Y.", "nyfamct": "Family Court", "nycivct": "Civil Court", "nysurct": "Surrogate's Court"}
    who = " (%s, %s, %s)" % (row[0], courts.get(row[1]) or (LX.COURT.get(row[1], row[1]) if LX else row[1]), row[2]) if row else ""
    n = sum(x for _, x, _ in negs)'''
a3='''            if re.search(r"overrul|abrogat|supersed", w, re.I): words = " “…%s…”" % re.sub(r"\\s+", " ", w).strip(); break'''
b3='''            if re.search(r"overrul|abrogat|supersed", w, re.I): words = " “…%s…”" % re.sub(r"\\s+", " ", re.sub(r"\\s?\\*\\d+\\b", "", w)).strip(); break'''
for x,y in ((a,b),(a2,b2),(a3,b3)):
    assert t.count(x)==1, x[:60]; t=t.replace(x,y)
open(p,"w").write(t)
s=open("/opt/banksy/lex/apply_negative_patch.py").read()
open("/opt/banksy/lex/apply_negative_patch.py","w").write(s + "\n# follow-up applied in place on the box Nov 30 2026: prefer the highest court's opinion, readable court names, star pages stripped from the quoted words\n")
print("ok")
