"""Narrow the 'disavowed' rule (Nov 30 2026): '..., fabricated evidence' after Monell, or 'circumstances which do not exist'
after Morley v Arricale, were read as a court calling the cited case nonexistent. Now the fake-word must describe a case /
citation, and 'does not exist' must sit right against the citation. Index rebuild via RULES bump (nightly)."""
import shutil
p="/opt/banksy/lex/cite_check.py"; t=open(p).read()
a='''DISAVOW_AFTER = re.compile(r"^[^;]{0,45}?(?:,|—|–|\\()\\s*(?:a|an|which (?:is|are|was|were)|both|each|all)?\\s*" + _FAKE + r"\\b"
                           r"|^[^;]{0,60}?\\b(?:that|which)\\s+(?:does|do|did)\\s+not\\s+exist", re.I)'''
b='''DISAVOW_AFTER = re.compile(r"^[^;]{0,45}?(?:,|—|–|\\()\\s*(?:a|an|which (?:is|are|was|were)|both|each|all)?\\s*" + _FAKE + r"\\s+(?:case|citation|authorit\\w*|decision|opinion)s?\\b"
                           r"|^\\s*[\\])]?\\s*,?\\s*(?:a\\s+(?:case|decision)\\s+)?(?:that|which)\\s+(?:does|did)\\s+not\\s+exist", re.I)'''
if "authorit\\\\w*|decision|opinion)s?" not in t:
    assert t.count(a)==1, "anchor"; shutil.copy2(p, p+".bak-dis2"); t=t.replace(a,b); open(p,"w").write(t)
u="/opt/banksy/lex/cite_index.py"; s=open(u).read()
if 'neg-2 dis-2' not in s: s=s.replace('RULES = "wrap-1 neg-2"','RULES = "wrap-1 neg-2 dis-2"'); open(u,"w").write(s)
print("ok")
