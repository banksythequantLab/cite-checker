p="/opt/banksy/lex/cite_check.py"; t=open(p).read()
a='''    if nm:
        p = t.rfind(nm.split(" v")[0][:20], max(0, m.start() - 320), m.start())
        if p >= 0:
            b = NEG_BEFORE.search(t[max(0, p - 70):p])
            if b: return "overruled" if "overrul" in b.group("kind").lower() else "abrogated"
    return None'''
b='''    if nm and len(nm) <= 90 and not re.search(r"\\s(?:in|by)\\s", nm):          # "overruled Mitchell in Battalla v State" names two cases: skip
        p = t.rfind(nm.split(" v")[0][:20], max(0, m.start() - 320), m.start())
        if p >= 0:
            b = NEG_BEFORE.search(t[max(0, p - 70):p])
            if b and not NEG_DOUBT.search(t[max(0, p - 70 + b.start() - 130):max(0, p - 70 + b.start())]):
                return "overruled" if "overrul" in b.group("kind").lower() else "abrogated"
    return None'''
assert t.count(a)==1; t=t.replace(a,b)
a2="def neg_kind(t, m, nm):"
b2='''NEG_DOUBT = re.compile(r"\\b(?:contention|argument|argues|argued|contends|contended|claims?|claimed|asserts?|asserted|suggests?|suggested)\\s+that\\b|\\b(?:not|never|whether|nor)\\b", re.I)

def neg_kind(t, m, nm):'''
assert t.count(a2)==1; t=t.replace(a2,b2,1); open(p,"w").write(t)
u="/opt/banksy/lex/cite_index.py"; s=open(u).read(); s=s.replace('RULES = "wrap-1 neg-1"','RULES = "wrap-1 neg-2"'); open(u,"w").write(s)
print("ok")
