"""Id. / supra resolution for cite_check.py (Nov 30 2026).

"Id." / "Id. at 570" / "see id. at 570" / "Ibid." follow the authority cited just before them; "Iqbal, supra, at 679"
follows the latest earlier full citation whose case name contains that name. Once resolved they get the same checks
as "556 U.S. at 679": quotations against that case's text, and the pin cite against its pages. An Id. after a statute
is noted, not flagged. Idempotent; backup cite_check.py.bak-idsupra."""
import shutil
P = "/opt/banksy/lex/cite_check.py"
t = open(P).read()
if "ID_RE = " in t:
    print("already patched"); raise SystemExit
shutil.copy2(P, P + ".bak-idsupra")

def sub(a, b):
    global t
    assert t.count(a) == 1, ("anchor", a[:80], t.count(a))
    t = t.replace(a, b)

sub('SHORT_RE = re.compile(r"(?<![\\w.])(?P<vol>\\d{1,4})\\s+(?P<rep>%s)\\s+at\\s+(?P<pin>\\d+)" % REP_ALT)\n',
    'SHORT_RE = re.compile(r"(?<![\\w.])(?P<vol>\\d{1,4})\\s+(?P<rep>%s)\\s+at\\s+(?P<pin>\\d+)" % REP_ALT)\n'
    'ID_RE = re.compile(r"(?<![\\w.])(?:[Ii]d|[Ii]bid)\\.(?:\\s*,?\\s*at\\s+(?P<pin>\\d+(?:\\s*[-\\u2013]\\s*\\d+)?(?:\\s*n\\.?\\s*\\d+)?))?")\n'
    'SUPRA_RE = re.compile(r"(?P<sname>[A-Z][\\w\'\\u2019&.-]*(?:\\s+(?:v\\.?|[A-Z&][\\w\'\\u2019&.-]*)){0,5}),\\s+supra(?:\\s*,\\s*at\\s+(?P<pin>\\d+(?:\\s*[-\\u2013]\\s*\\d+)?(?:\\s*n\\.?\\s*\\d+)?))?")\n')

# scan: pick them up after the short forms
sub('''        if free(*m.span()): taken.append(m.span()); out.append({"kind": "short", "start": m.start(), "end": m.end(), "cite": m.group(0), "vol": m.group("vol"), "rep_raw": m.group("rep"), "pin": m.group("pin")})
''', '''        if free(*m.span()): taken.append(m.span()); out.append({"kind": "short", "start": m.start(), "end": m.end(), "cite": m.group(0), "vol": m.group("vol"), "rep_raw": m.group("rep"), "pin": m.group("pin")})
    for m in SUPRA_RE.finditer(text):
        if free(*m.span()): taken.append(m.span()); out.append({"kind": "supra", "start": m.start(), "end": m.end(), "cite": m.group(0), "sname": m.group("sname"), "pin": m.group("pin")})
    for m in ID_RE.finditer(text):
        if free(*m.span()): taken.append(m.span()); out.append({"kind": "id", "start": m.start(), "end": m.end(), "cite": m.group(0), "pin": m.group("pin")})
''')

# run: one branch for short / id / supra
sub('''    text, cites = scan(text); prev_end = 0; full = {}; bytn = {}; last_case = None
''', '''    text, cites = scan(text); prev_end = 0; full = {}; bytn = {}; last_case = None; last_auth = None
''')
sub('''                check_case(conn, c, text, prev_end); full.setdefault((c["vol"], c.get("reporter")), c["n"]); bytn[c["n"]] = c; last_case = c
            elif c["kind"] == "slip": check_slip(conn, c); last_case = c
            elif c["kind"] == "statute": check_statute(conn, c)
''', '''                check_case(conn, c, text, prev_end); full.setdefault((c["vol"], c.get("reporter")), c["n"]); bytn[c["n"]] = c; last_case = c; last_auth = c["n"]
            elif c["kind"] == "slip": check_slip(conn, c); last_case = c; last_auth = ("slip opinion", c["n"])
            elif c["kind"] == "statute": check_statute(conn, c); last_auth = ("statute", c["n"])
''')
sub('''            elif c["kind"] == "usc": c.update(status="not_covered", notes=["federal statute (%s U.S.C. § %s): the library holds New York law only - not checked" % (c["title"], c["sec"])])
            elif c["kind"] == "short":
                canon = REP_BY[_norm_rep(c["rep_raw"])][0]; k = full.get((c["vol"], canon))
                c.update(status="short", notes=["short form of #%d" % k] if k else ["short form with no full citation earlier in the draft"])
                if not k: c["status"] = "check"
                else:''', '''            elif c["kind"] == "usc": c.update(status="not_covered", notes=["federal statute (%s U.S.C. § %s): the library holds New York law only - not checked" % (c["title"], c["sec"])]); last_auth = ("statute", c["n"])
            elif c["kind"] in ("short", "id", "supra"):
                k, note, flag = None, "", True
                if c["kind"] == "short":
                    canon = REP_BY[_norm_rep(c["rep_raw"])][0]; k = full.get((c["vol"], canon))
                    note = ("short form of #%d" % k) if k else "short form with no full citation earlier in the draft"
                elif c["kind"] == "id":
                    if isinstance(last_auth, int): k = last_auth; note = "Id. - refers to #%d (%s)" % (k, bytn[k].get("name") or bytn[k]["cite"])
                    elif last_auth: note = "Id. - refers to #%d (a %s); not followed" % (last_auth[1], last_auth[0]); flag = False
                    else: note = "Id. with no earlier citation in the draft"
                else:
                    k = _supra_target(c["sname"], bytn)
                    note = ("supra - refers to #%d (%s)" % (k, bytn[k].get("name") or bytn[k]["cite"])) if k else "supra: no earlier full citation in the draft matches “%s”" % c["sname"]
                c.update(status="short", notes=[note])
                if k: last_auth = k
                if not k:
                    if flag: c["status"] = "check"
                else:''')
sub('def _pin_check(c, qres, pin, first_page, paged):', '''def _supra_target(sname, bytn):
    """Latest earlier full case citation whose name contains the last significant word of a supra reference."""
    words = [w.lower() for w in re.findall(r"[A-Za-z][A-Za-z'’]{3,}", sname or "") if w.lower() not in ("supra", "corp", "inc", "company", "people", "matter", "state", "united", "states")]
    if not words: return None
    hits = [k for k, x in bytn.items() if x.get("name") and words[-1] in x["name"].lower()]
    return max(hits) if hits else None

def _pin_check(c, qres, pin, first_page, paged):''')
sub('for k in ("start", "end", "rep_raw", "_texts", "_qend", "_paged"): c.pop(k, None)',
    'for k in ("start", "end", "rep_raw", "_texts", "_qend", "_paged", "sname"): c.pop(k, None)')
open(P, "w").write(t); print("patched")
