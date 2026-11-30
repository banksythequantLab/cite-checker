"""Adds /api/email to citepub: check a brief sent to check@nota.lawyer (raw MIME posted by the Email Worker).
Idempotent; backs up app.py to app.py.bak-email."""
import os, shutil
P = "/opt/banksy/lex/citepub/app.py"
t = open(P).read()
if "/api/email" in t:
    print("already patched"); raise SystemExit
shutil.copy2(P, P + ".bak-email")
t = t.replace('import extract_file, ratelimit, support  # noqa: E402',
              'import extract_file, ratelimit, support, mailreply  # noqa: E402', 1)
t = t.replace('ratelimit.LIMITS["/support"] =',
              'ratelimit.LIMITS["/api/email"] = (int(os.environ.get("RL_EMAIL_MIN", 20)), int(os.environ.get("RL_EMAIL_DAY", 400)))          # per relay address\n'
              'ratelimit.LIMITS["/mail-sender"] = (int(os.environ.get("RL_SENDER_MIN", 2)), int(os.environ.get("RL_SENDER_DAY", 20)))      # per sender\n'
              'ratelimit.LIMITS["/support"] =', 1)
t += '''

@app.post("/api/email")
async def email_check(request: Request):
    """Raw MIME from the check@nota.lawyer Email Worker -> raw MIME reply (200), or 204 = send nothing.
    Nothing here is stored: not the brief, not the address, not the result."""
    from fastapi.responses import Response
    raw = await request.body()
    if len(raw) > 16 * 1024 * 1024: return Response(status_code=204)
    msg = mailreply.parse(raw)
    sender = mailreply.sender_of(msg, request.headers.get("x-mail-from") or "")
    if mailreply.skip_reason(msg, sender): return Response(status_code=204)
    def reply(text, html_body=None):
        return Response(mailreply.compose(msg, sender, text, html_body), media_type="message/rfc822")
    ok, why = ratelimit.check("/mail-sender", sender.lower())
    if not ok:
        return reply("Not checked: %s. Please wait and send it again, or use https://cite.nota.lawyer/" % why.replace("rate limit: ", "limit of ").replace("address", "sender"))
    name, data = mailreply.document(msg)
    try:
        if name:
            text, what = extract_file.extract(name, data), name
        else:
            text, what = mailreply.body_text(msg), "the text of your email"
    except extract_file.ExtractError as e:
        return reply("Could not read %s: %s.\\n\\n%s" % (name, e, mailreply.HOWTO))
    if len(text) > MAX_CHARS:
        return reply("Not checked: %s is %d characters; the limit is %d. Split it and send the parts.\\n\\n%s" % (what, len(text), MAX_CHARS, mailreply.HOWTO))
    n = len(CC.scan(text)[1])
    if n == 0:
        return reply("No legal citations were found in %s.\\n\\n%s" % (what, mailreply.HOWTO))
    if n > MAX_CITES:
        return reply("Not checked: more than %d citations in one document. Split it and send the parts.\\n\\n%s" % (MAX_CITES, mailreply.HOWTO))
    import asyncio
    def _run():
        if not _slots.acquire(timeout=120): return None
        conn = None
        try:
            conn = _db(); return CC.run(text, conn)
        finally:
            _slots.release()
            try:
                if conn is not None: conn.close()
            except Exception: pass
    try:
        res = await asyncio.get_running_loop().run_in_executor(None, _run)
    except Exception as e:
        return reply("The check failed on our side (%s). Please try again later or use https://cite.nota.lawyer/" % str(e)[:120])
    if res is None:
        return reply("The checker was busy with other briefs. Please send it again in a few minutes.")
    cards = [_card(c) for c in res["citations"]]
    _count("email_checks"); _count("citations", len(cards))
    return reply(*mailreply.report(cards, what, res.get("limits", "")))
'''
open(P, "w").write(t); print("patched")
