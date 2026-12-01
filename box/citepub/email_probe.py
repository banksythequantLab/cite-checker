#!/usr/bin/env python3
"""email_probe.py - weekly end-to-end test of check@nota.lawyer (Dec 1 2026).
Mails check@nota.lawyer from the box's mailbox with a fresh random nonce. The message is marked Auto-Submitted, so the
checker records the nonce's arrival and sends NO reply. The Morning Brief compares the two the next morning.
Run as banksiai:  /opt/banksy/venv/bin/python /opt/banksy/lex/citepub/email_probe.py [--dry]"""
import sys, os, json, base64, secrets, datetime
from email.mime.text import MIMEText
STATE = "/opt/banksy/lex/citepub/state"
sys.path.insert(0, "/opt/banksy/mailguard")

def main(dry=False):
    import banksy_actor as ACT
    os.makedirs(STATE, exist_ok=True)
    nonce = secrets.token_hex(16)
    msg = MIMEText("Automated weekly test of the check@nota.lawyer address, sent by the Banksy box. No reply is sent.\n", _charset="utf-8")
    msg["To"] = "check@nota.lawyer"; msg["From"] = ACT.MAILBOX
    msg["Subject"] = "cite-mail weekly test"
    msg["Auto-Submitted"] = "auto-generated"; msg["X-Cite-Probe"] = nonce
    if dry:
        print(msg.as_string()); return
    tmp = os.path.join(STATE, "probe.nonce.tmp")
    open(tmp, "w").write(nonce); os.chmod(tmp, 0o644); os.replace(tmp, os.path.join(STATE, "probe.nonce"))
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
    r = ACT._svc(ACT.SCOPES_SEND).users().messages().send(userId="me", body={"raw": raw}).execute()
    sent = {"at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "id": r.get("id")}
    json.dump(sent, open(os.path.join(STATE, "probe_sent.json"), "w"))
    print("sent", sent)

if __name__ == "__main__":
    main("--dry" in sys.argv)
