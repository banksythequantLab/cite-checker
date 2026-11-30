"""Pin-cite checking for cite_check.py (Nov 30 2026).

When a quotation is attributed to a pinpoint page ("550 U.S. 544, 570" or "550 U.S. at 570"), find the page of the
opinion the quoted words are actually on and compare. Page numbers come from the reporter's own star paging in the
opinion text ("*570"), which CourtListener's copy carries for U.S. Reports and most Federal Reporter opinions. The
New York library's text has no official-reporter page numbers, so New York pin cites are reported as not checked.
Idempotent; backup cite_check.py.bak-pin."""
import shutil
P = "/opt/banksy/lex/cite_check.py"
t = open(P).read()
if "def _pin_check(" in t:
    print("already patched"); raise SystemExit
shutil.copy2(P, P + ".bak-pin")

def sub(a, b, n=1):
    global t
    assert t.count(a) == n, ("anchor", a[:70], t.count(a))
    t = t.replace(a, b)

# 1. keep the pin from the citation (full and short forms)
sub('"page": m.group("page"),', '"page": m.group("page"), "pin": m.group("pin"),')
sub('out.append({"kind": "short", "start": m.start(), "end": m.end(), "cite": m.group(0), "vol": m.group("vol"), "rep_raw": m.group("rep")})',
    'out.append({"kind": "short", "start": m.start(), "end": m.end(), "cite": m.group(0), "vol": m.group("vol"), "rep_raw": m.group("rep"), "pin": m.group("pin")})')

# 2. keep the paged CourtListener text whenever national() loads it
t = t.replace('own_text = _nat_clean(t); c["text_source"] = "courtlistener"',
              'own_text = _nat_clean(t); c["_paged"] = clean(t); c["text_source"] = "courtlistener"')

# 3. the checker itself
sub('def check_quote(q, texts):', r'''_STAR = re.compile(r"(?<![\w*])\*(\d{1,5})(?!\w)")

def _pin_ranges(pin):
    """', 570' / ', 87-88' / ', 1338-39' / ', 570, 573' / '570' -> [(570, 570), ...]; footnote-only pins ('n. 3') ignored."""
    out = []
    for fn, a, b in re.findall(r"(n\.?\s*)?(\d+)(?:\s*[-–]\s*(\d+))?", pin or ""):
        if fn: continue
        lo = int(a); hi = int(a[:len(a) - len(b)] + b) if b else lo
        if hi < lo: hi = lo
        out.append((lo, hi))
    return out

def _paged_text(c):
    """Opinion text that carries the reporter's star paging, cached on the citation; '' when there is none."""
    if "_paged" in c: return c["_paged"] or ""
    raw = ""
    try:
        if NAT and NAT.available() and c.get("rep_raw"):
            hits = NAT.lookup(c["vol"], REP_BY[_norm_rep(c["rep_raw"])][1], c["page"])
            if c.get("name"): hits = [h for h in hits if _nat_sim(c["name"], h) >= 0.7]
            if len(hits) == 1: raw = clean(NAT.text(hits[0]["id"]) or "")
    except Exception:
        raw = ""
    c["_paged"] = raw; return raw

def _segments(raw, first):
    """[((lo, hi), normalized text of those pages)] split at the reporter's star pages, or None when the text has none."""
    try: first = int(first)
    except (TypeError, ValueError): return None
    ms = [m for m in _STAR.finditer(raw or "") if first < int(m.group(1)) <= first + 900]
    if len(ms) < 2: return None
    vals = [int(m.group(1)) for m in ms]
    if vals[0] > first + 40 or sum(1 for a, b in zip(vals, vals[1:]) if b >= a) < 0.8 * (len(vals) - 1): return None
    segs = [((first, vals[0] - 1), qnorm(raw[:ms[0].start()]))]
    for i, m in enumerate(ms):
        segs.append(((vals[i], vals[i]), qnorm(raw[m.end():ms[i + 1].start() if i + 1 < len(ms) else len(raw)])))
    return segs

def _quote_pages(q, segs):
    frags = sorted([f for f in (qnorm(x).strip(" ,;.") for x in re.split(r"\.\s?\.\s?\.|…|\[[^\]]{0,40}\]", q)) if len(f) >= 12], key=len, reverse=True)
    if not frags: return []
    f = frags[0]; found = [pr for pr, nt in segs if f in nt]
    if len(found) > 1 and found[0] == segs[0][0]: found = found[1:]          # front matter (syllabus / headnotes) only when nothing else has it
    if not found:
        for (pa, na), (pb, nb) in zip(segs, segs[1:]):
            if f in na + " " + nb: found.append((pa[0], pb[1]))
    return found

def _fmt_pages(rs):
    return ", ".join(("%d" % lo) if lo == hi else ("%d-%d" % (lo, hi)) for lo, hi in rs)

def _pin_check(c, qres, pin, first_page, paged):
    """Compare each exact quotation's page with the pin cite. Returns notes for wrong pins ([] = nothing wrong)."""
    pins = _pin_ranges(pin)
    if not pins or not qres: return []
    segs = _segments(paged, first_page); bad = []
    for q in qres:
        if q.get("result") != "exact": continue
        if not segs:
            q["pin"] = "unchecked"; q["detail"] = ((q.get("detail") or "") + "; " if q.get("detail") else "") + "pin cite not checked: the opinion text here has no reporter page numbers"
            continue
        where = _quote_pages(q["quote"], segs)
        if not where:
            q["pin"] = "unchecked"; q["detail"] = ((q.get("detail") or "") + "; " if q.get("detail") else "") + "pin cite not checked: the words were matched in other opinions, not located in this one's paged text"
            continue
        if any(lo <= phi and plo <= hi for lo, hi in where for plo, phi in pins):
            q["pin"] = "ok"; q["detail"] = ((q.get("detail") or "") + "; " if q.get("detail") else "") + "on page %s, as cited" % _fmt_pages(where[:3])
        else:
            q["pin"] = "wrong"; q["detail"] = ((q.get("detail") or "") + "; " if q.get("detail") else "") + "on page %s of the opinion, not page %s" % (_fmt_pages(where[:3]), _fmt_pages(pins))
            bad.append("pin cite: the quotation “%s” is on page %s of the opinion, not page %s as cited" % (q["quote"][:60] + ("…" if len(q["quote"]) > 60 else ""), _fmt_pages(where[:3]), _fmt_pages(pins)))
    return bad

def check_quote(q, texts):''')

# 4. run it for full citations ...
sub('''    c.update(status=status, notes=notes, quotes=qres); c["has_text"] = bool(own_text); c["_texts"] = ([own_text] if own_text else []) + ctexts''',
    '''    if qres and _pin_ranges(c.get("pin")):
        for n in _pin_check(c, qres, c.get("pin"), c.get("page"), _paged_text(c)):
            notes.append(n)
            if status == "verified": status = "check"
    c.update(status=status, notes=notes, quotes=qres); c["has_text"] = bool(own_text); c["_texts"] = ([own_text] if own_text else []) + ctexts''')
# ... and for short forms ("550 U.S. at 570")
sub('''                    c["quotes"] = qres
''', '''                    c["quotes"] = qres
                    if qres and _pin_ranges(c.get("pin")):
                        for n in _pin_check(c, qres, c.get("pin"), bytn[k].get("page"), _paged_text(bytn[k])):
                            c["notes"].append(n); c["status"] = "check"
''')
sub('for k in ("start", "end", "rep_raw", "_texts", "_qend"): c.pop(k, None)',
    'for k in ("start", "end", "rep_raw", "_texts", "_qend", "_paged"): c.pop(k, None)')
open(P, "w").write(t); print("patched")
