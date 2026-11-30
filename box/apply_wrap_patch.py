"""cite_check.clean(): a single line break inside a paragraph becomes a space (same length, so offsets hold).
Case names wrapped across lines (email bodies wrap at ~76 chars; PDFs break every line) were read as only their
second half, e.g. "Bell Atlantic\nCorp. v. Twombly" -> "Corp. v Twombly" -> a false WRONG CASE. Backup: .bak-wrap"""
import shutil
P = "/opt/banksy/lex/cite_check.py"; t = open(P).read()
a = '    return re.sub(r"[ \\t]+", " ", t)\n\n# ------------------------------------------------------------------ quotes'
b = ('    t = re.sub(r"(?<=\\S)[ \\t]*\\r?\\n(?![ \\t]*\\r?\\n)(?=[ \\t]*\\S)", lambda m: " " * len(m.group(0)), t)   # wrapped lines -> one line (same length)\n'
     '    return re.sub(r"[ \\t]+", " ", t)\n\n# ------------------------------------------------------------------ quotes')
if "wrapped lines -> one line" in t: print("already"); raise SystemExit
assert t.count(a) == 1, "anchor"
shutil.copy2(P, P + ".bak-wrap"); open(P, "w").write(t.replace(a, b)); print("patched")
