"""citepub: serve the Word add-in (taskpane, manifest, icons) from ui/word at /word/<file> (Nov 30 2026). Whitelisted names only."""
import shutil
P = "/opt/banksy/lex/citepub/app.py"; t = open(P).read()
if '@app.get("/word/{name}")' in t: print("already patched"); raise SystemExit
shutil.copy2(P, P + ".bak-word")
t += r'''

# ---- Word add-in files (ui/word): the task pane calls /api/check on this same origin ----------------------------------
_WORD = {"taskpane.html": "text/html", "manifest.xml": "application/xml", "icon-16.png": "image/png", "icon-32.png": "image/png",
         "icon-64.png": "image/png", "icon-80.png": "image/png"}

@app.get("/word/{name}")
def word_file(name: str):
    if name not in _WORD: raise HTTPException(404, "not found")
    hdr = {"Cache-Control": "no-cache"}
    if name == "manifest.xml": hdr["Content-Disposition"] = 'attachment; filename="legal-cite-checker-manifest.xml"'
    return FileResponse(os.path.join(HERE, "ui", "word", name), media_type=_WORD[name], headers=hdr)
'''
open(P, "w").write(t); print("patched")
