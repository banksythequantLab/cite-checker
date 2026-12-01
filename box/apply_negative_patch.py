"""Negative-treatment warning (Nov 30 2026): 'a later opinion in the library says this case was overruled'.

cite_index.py records, next to every citation it indexes, whether the opinion printing it says the cited case was
overruled / abrogated / superseded - "X, 53 NY2d 225, overruled by ...", "overruling X (53 NY2d 225)",
"the Court of Appeals implicitly overruled X (65 NY2d 931)". Those rows go into cite_pairs under name_key '=neg:<kind>'.
cite_check.py then warns (status CHECK) with the later court's own words; 'on other grounds' is a note only.
Needs one full index rebuild (RULES bump). Idempotent; backups .bak-neg."""
import shutil
CC = "/opt/banksy/lex/cite_check.py"; CI = "/opt/banksy/lex/cite_index.py"
t = open(CC).read(); u = open(CI).read()
if "def neg_kind(" in t:
    print("already patched"); raise SystemExit
shutil.copy2(CC, CC + ".bak-neg"); shutil.copy2(CI, CI + ".bak-neg")

def sub(s, a, b):
    assert s.count(a) == 1, ("anchor", a[:80], s.count(a))
    return s.replace(a, b)

t = sub(t, "def corroborate(conn, vol, canon, forms, page, name):", r'''NEG_AFTER = re.compile(r"\s*[,;]?\s*(?:\([^)]{0,80}\)\s*,?\s*)?(?:(?:affd|aff'd|revd|rev'd|mod|lv denied|lv dismissed|cert denied)[^;()]{0,140}?[,;]\s*)?"
                       r"(?P<kind>overruled|abrogated|superseded by statute|superseded)(?P<other>\s+(?:in part\s+)?(?:on other grounds|in other respects))?\b", re.I)
NEG_BEFORE = re.compile(r"\b(?P<kind>overruling|abrogating|we\s+(?:now\s+|hereby\s+)?overrule|we\s+(?:now\s+)?abrogate|"
                        r"(?:implicitly\s+|thereby\s+|expressly\s+|effectively\s+|thus\s+)?(?:overruled|abrogated))"
                        r"(?:\s+(?:in part|sub silentio))?\s*,?\s*(?:see\s+)?(?:the\s+(?:holding|rule)\s+(?:of|in)\s+)?$", re.I)

def neg_kind(t, m, nm):
    """How the opinion printing citation m treats the cited case: 'overruled', 'abrogated', 'superseded by statute',
    '... on other grounds', or None. Passive forms must follow the citation; active forms must come right before the name."""
    a = NEG_AFTER.match(t, m.end())
    if a:
        k = a.group("kind").lower()
        return k + (" on other grounds" if a.group("other") else "")
    if nm:
        p = t.rfind(nm.split(" v")[0][:20], max(0, m.start() - 320), m.start())
        if p >= 0:
            b = NEG_BEFORE.search(t[max(0, p - 70):p])
            if b: return "overruled" if "overrul" in b.group("kind").lower() else "abrogated"
    return None

def _neg_note(conn, c, forms, negs):
    """(strong?, note) for the most recent opinion in the library that reports negative treatment of this citation."""
    ids = [i for _, _, s in negs for i in s]
    row = conn.execute("select case_name, court_id, decision_date, text_plain from opinions where id = any(%s) order by decision_date desc limit 1", (ids,)).fetchone() if ids else None
    strong = any("other grounds" not in k for k, _, _ in negs)
    kind = next((k for k, _, _ in negs if "other grounds" not in k), negs[0][0])
    words = ""
    if row:
        tx = clean(row[3] or ""); rx = re.compile(r"(?<![\w.])%s\s+(?:%s)\s+%s(?!\d)" % (c["vol"], "|".join(_form_rx(f) for f in forms), c["page"]))
        for m in rx.finditer(tx):
            w = tx[max(0, m.start() - 170):m.end() + 130]
            if re.search(r"overrul|abrogat|supersed", w, re.I): words = " “…%s…”" % re.sub(r"\s+", " ", w).strip(); break
    who = " (%s, %s, %s)" % (row[0], (LX.COURT.get(row[1], row[1]) if LX else row[1]), row[2]) if row else ""
    n = sum(x for _, x, _ in negs)
    if strong:
        return True, "a later opinion in the library says this case was %s%s%s%s - confirm it is still good law before relying on it" % (
            kind, who, (" and %d more" % (n - 1)) if n > 1 else "", words)
    return False, "a later opinion in the library notes it was %s%s%s - check that the point you cite it for survives" % (kind, who, words)

def corroborate(conn, vol, canon, forms, page, name):''')
t = sub(t, '''        support, other, ids, yrs, dis, dis_ids = 0, {}, [], [], 0, []
''', '''        support, other, ids, yrs, dis, dis_ids, neg = 0, {}, [], [], 0, [], []
''')
t = sub(t, '''            if key == "=disavowed": dis += n; dis_ids += list(samples or []); continue       # a court said it does not exist
''', '''            if key.startswith("=neg:"): neg.append((key[5:], n, list(samples or [])[:3])); continue      # a later court said overruled etc.
            if key == "=disavowed": dis += n; dis_ids += list(samples or []); continue       # a court said it does not exist
''')
t = sub(t, '''                "disavowed": dis, "dis_ids": dis_ids[:3]}
''', '''                "disavowed": dis, "dis_ids": dis_ids[:3], "neg": neg}
''')
t = sub(t, '''    if beyond and not support and not natok:
        status = "not_found"; notes.append("volume %s of %s is beyond the latest published (about %d)" % (c["vol"], canon, vmax))''',
'''    if co.get("neg") and status in ("verified", "check"):
        try:
            strong, nn = _neg_note(conn, c, forms, co["neg"]); notes.append(nn)
            if strong and status == "verified": status = "check"
        except Exception:
            pass
    if beyond and not support and not natok:
        status = "not_found"; notes.append("volume %s of %s is beyond the latest published (about %d)" % (c["vol"], canon, vmax))''')

u = sub(u, 'RULES = "wrap-1"   ', 'RULES = "wrap-1 neg-1"')
u = sub(u, '''        last_end, last_name = m.end(), nm
        if not nm: continue
        key = "=disavowed" if C.disavowed(t, m.start(), m.end()) else " ".join(C.norm_name(nm))[:80]   # a court calling it nonexistent is not support
''', '''        last_end, last_name = m.end(), nm
        if not nm: continue
        key = "=disavowed" if C.disavowed(t, m.start(), m.end()) else " ".join(C.norm_name(nm))[:80]   # a court calling it nonexistent is not support
        nk = C.neg_kind(t, m, nm) if key != "=disavowed" else None
        if nk:                                     # this opinion says the cited case was overruled / abrogated / superseded
            k2 = (canon, int(m.group("vol")), int(m.group("page")), "=neg:" + nk)
            if k2 not in seen: seen.add(k2); yield k2 + (nm[:160], None)
''')
open(CC, "w").write(t); open(CI, "w").write(u); print("patched")

# follow-up applied in place on the box Nov 30 2026: prefer the highest court's opinion, readable court names, star pages stripped from the quoted words
