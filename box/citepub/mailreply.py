# -*- coding: utf-8 -*-
"""mailreply - check a brief sent by email to check@nota.lawyer (Nov 29 2026).

A Cloudflare Email Worker receives the message and posts the raw MIME here (citepub /api/email). This module
only parses the incoming message and builds the reply; the check itself is the same cite_check run the web page
uses. Nothing is written to disk: the brief, the sender's address and the result exist only in memory for the
length of the request, and the reply email is the only copy of the result."""
import html, re
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from email.utils import formatdate, make_msgid, parseaddr

FROM = "Legal Cite Checker <check@nota.lawyer>"
DOC_EXT = (".pdf", ".docx", ".txt", ".doc")
ATTN = ("NOT_FOUND", "WRONG_CASE", "MISQUOTE", "REPEALED", "CHECK", "SHORT_CITE", "NOT_COVERED", "ERROR")
LABEL = {"NOT_FOUND": "NOT FOUND", "WRONG_CASE": "WRONG CASE", "MISQUOTE": "MISQUOTE", "REPEALED": "REPEALED", "CHECK": "CHECK",
         "SHORT_CITE": "SHORT CITE", "NOT_COVERED": "NOT COVERED", "ERROR": "ERROR", "UNQUOTED": "OK", "VERIFIED": "OK"}
PRIVACY = ("Privacy: your message was read in memory on the checker's own server and not stored - no copy of the brief, "
           "your address or this result is kept there, and this reply is the only copy of the result. The email passed "
           "through Cloudflare's mail routing on the way in and out, the same as any email to nota.lawyer. The only outside call: for a case decided after the checker's nationwide index (September 2026), that citation and case name - never the brief - are looked up on CourtListener.")


def parse(raw: bytes):
    return BytesParser(policy=policy.default).parsebytes(raw)


def skip_reason(msg, sender: str):
    """Messages that must never get an answer: auto-replies, lists, bounces, our own address (loop guard)."""
    a = (msg.get("Auto-Submitted") or "no").strip().lower()
    if a != "no": return "auto-submitted"
    if (msg.get("Precedence") or "").strip().lower() in ("bulk", "list", "junk"): return "bulk"
    if msg.get("List-Id") or msg.get("List-Unsubscribe"): return "mailing list"
    s = (sender or "").lower()
    if not s or "@" not in s: return "no sender"
    local, dom = s.rsplit("@", 1)
    if dom == "nota.lawyer" or dom.endswith(".nota.lawyer"): return "own domain"
    if local in ("mailer-daemon", "postmaster", "noreply", "no-reply", "donotreply", "do-not-reply"): return "robot sender"
    return ""


def document(msg):
    """-> (filename, bytes) of the first brief-like attachment, or (None, None)."""
    for part in msg.iter_attachments():
        name = (part.get_filename() or "").strip()
        if name.lower().endswith(DOC_EXT):
            return name, part.get_payload(decode=True) or b""
    return None, None


def body_text(msg) -> str:
    part = msg.get_body(preferencelist=("plain", "html"))
    if part is None: return ""
    t = part.get_content()
    if part.get_content_subtype() == "html":
        t = re.sub(r"(?is)<(script|style).*?</\1>", " ", t)
        t = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>", "\n", t)
        t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    out = []
    for line in t.splitlines():
        if line.lstrip().startswith(">"): continue                       # quoted earlier mail
        if re.match(r"\s*On .{6,120} wrote:\s*$", line): break            # start of a quoted reply
        out.append(line)
    return "\n".join(out).strip()


def _q(s, n=110):
    s = s or ""
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + "…"


def _lines(cards):
    att = [c for c in cards if c["status"] in ATTN]
    ok = [c for c in cards if c["status"] not in ATTN]
    att.sort(key=lambda c: ATTN.index(c["status"]))
    return att, ok


def _one_text(c):
    name = c.get("case_name_in_brief") or ""
    s = "%-11s %s%s" % (LABEL.get(c["status"], c["status"]), (name + ", ") if name and c.get("kind") == "case" else "", c.get("citation", ""))
    for n in c.get("notes") or []: s += "\n      - " + n
    for q in c.get("quotes") or []:
        s += "\n      - quote %s: \"%s\"%s" % (q.get("state"), _q(q.get("quote")), (" - " + q["detail"]) if q.get("detail") else "")
    if c.get("cl_url"): s += "\n      - " + c["cl_url"]
    return s


def _summary(cards):
    counts = {}
    for c in cards: counts[LABEL.get(c["status"], c["status"])] = counts.get(LABEL.get(c["status"], c["status"]), 0) + 1
    return "%d citation%s: " % (len(cards), "" if len(cards) == 1 else "s") + ", ".join("%d %s" % (v, k) for k, v in sorted(counts.items(), key=lambda kv: -kv[1]))


def report(cards, what: str, limits: str):
    att, ok = _lines(cards)
    t = ["Legal Cite Checker - results for %s" % what, "", _summary(cards), ""]
    if att:
        t += ["NEEDS A LOOK (%d)" % len(att), ""] + [_one_text(c) + "\n" for c in att]
    else:
        t += ["Nothing flagged. Every citation was found with the case name the brief gives it.", ""]
    if ok:
        t += ["LOOKS FINE (%d)" % len(ok), ""] + [_one_text(c) for c in ok] + [""]
    t += [limits, "", "A flag is a reason to look, not proof of a fake: read the opinion before you change or strike a citation.",
          "", PRIVACY, "", "Web version: https://cite.nota.lawyer/"]
    text = "\n".join(t)
    e = html.escape
    def row(c):
        notes = "".join("<li>%s</li>" % e(n) for n in c.get("notes") or [])
        notes += "".join("<li>quote %s: &ldquo;%s&rdquo;</li>" % (e(q.get("state") or ""), e(_q(q.get("quote"))) + ((" <i>(%s)</i>" % e(q["detail"])) if q.get("detail") else "")) for q in c.get("quotes") or [])
        if c.get("cl_url"): notes += '<li><a href="%s">%s</a></li>' % (e(c["cl_url"]), e(c.get("cl_case_name") or c["cl_url"]))
        bad = c["status"] in ATTN
        tag = '<b style="color:%s">%s</b>' % ("#b42318" if c["status"] in ("NOT_FOUND", "WRONG_CASE", "MISQUOTE", "REPEALED") else ("#8a6100" if bad else "#1a7f37"), e(LABEL.get(c["status"], c["status"])))
        name = c.get("case_name_in_brief") or ""
        return '<p style="margin:12px 0 2px">%s &nbsp; %s%s</p>%s' % (tag, ("<i>%s</i>, " % e(name)) if name and c.get("kind") == "case" else "", e(c.get("citation", "")),
                                                                    ('<ul style="margin:2px 0 8px;color:#444">%s</ul>' % notes) if notes else "")
    h = ['<div style="font-family:Georgia,serif;max-width:680px;color:#111">', "<h2 style=\"margin:0 0 4px\">Legal Cite Checker</h2>",
         "<p style=\"color:#555;margin:0 0 12px\">Results for %s &middot; %s</p>" % (e(what), e(_summary(cards)))]
    h += (["<h3>Needs a look (%d)</h3>" % len(att)] + [row(c) for c in att]) if att else ["<p>Nothing flagged. Every citation was found with the case name the brief gives it.</p>"]
    if ok: h += ["<h3>Looks fine (%d)</h3>" % len(ok)] + [row(c) for c in ok]
    h += ['<p style="color:#555;font-size:13px;margin-top:20px">%s</p>' % e(limits),
          '<p style="color:#555;font-size:13px">A flag is a reason to look, not proof of a fake: read the opinion before you change or strike a citation.</p>',
          '<p style="color:#555;font-size:13px">%s</p>' % e(PRIVACY), '<p><a href="https://cite.nota.lawyer/">cite.nota.lawyer</a></p></div>']
    return text, "\n".join(h)


HOWTO = ("To check a brief, email it to check@nota.lawyer as a .docx, .pdf or .txt attachment, or paste the text into the body "
         "of the email. You get one reply with every citation and what was found for it. Limits: 10 MB per file, 250 citations, "
         "a few checks per hour from one address.\n\nWeb version: https://cite.nota.lawyer/\n\n" + PRIVACY)


def compose(msg, sender: str, text: str, html_body: str = None):
    """The reply as raw MIME (ASCII only, so the Worker can pass it straight to message.reply)."""
    r = EmailMessage(policy=policy.SMTP)
    r["From"] = FROM
    r["To"] = sender
    subj = (msg.get("Subject") or "your brief").strip()
    r["Subject"] = subj if subj.lower().startswith("re:") else "Re: " + subj
    r["Date"] = formatdate(localtime=False)
    r["Message-ID"] = make_msgid(domain="nota.lawyer")
    r["Auto-Submitted"] = "auto-replied"
    mid = msg.get("Message-ID")
    if mid:
        r["In-Reply-To"] = mid
        r["References"] = ((msg.get("References") or "") + " " + mid).strip()
    r.set_content(text, cte="quoted-printable")
    if html_body: r.add_alternative(html_body, subtype="html", cte="quoted-printable")
    return r.as_bytes()


def sender_of(msg, envelope_from: str) -> str:
    return (envelope_from or parseaddr(msg.get("From") or "")[1] or "").strip()
