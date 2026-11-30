// check@nota.lawyer -> the box's citation checker -> one reply to the sender.
// Holds nothing: the raw message is passed to cite.nota.lawyer/api/email, which answers with the reply as raw MIME
// (200) or 204 when no answer must go out (auto-replies, lists, bounces, our own domain).
// Delivery: message.reply() first (Cloudflare allows it only when the incoming mail passed DMARC). Many firm domains
// publish no DMARC record, so if reply() is refused we send through Email Sending instead - but only when the
// sender's own domain authenticated the message (SPF pass for the envelope domain, or a DKIM pass signed by it),
// so a forged sender address cannot make this Worker mail a stranger.
import { EmailMessage } from "cloudflare:email";

const MAX = 15 * 1024 * 1024;

function senderAuthenticated(message) {
  const dom = (message.from.split("@")[1] || "").toLowerCase();
  if (!dom) return false;
  const ar = [message.headers.get("authentication-results"), message.headers.get("arc-authentication-results")]
    .filter(Boolean).join(" ; ").toLowerCase();
  const esc = dom.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const spf = new RegExp("spf=pass[^;]*smtp\\.mailfrom=[^;\\s]*@?" + esc + "(?![\\w.-])").test(ar);
  const dkim = new RegExp("dkim=pass[^;]*header\\.(d|i)=@?" + esc + "(?![\\w.-])").test(ar);
  return spf || dkim;
}

export default {
  async email(message, env, ctx) {
    if (message.rawSize > MAX) {
      message.setReject("Too large for the citation checker (15 MB limit). Use https://cite.nota.lawyer/ instead.");
      return;
    }
    const raw = await new Response(message.raw).arrayBuffer();
    let r;
    try {
      r = await fetch("https://cite.nota.lawyer/api/email", {
        method: "POST",
        body: raw,
        headers: { "content-type": "message/rfc822", "x-mail-from": message.from, "user-agent": "cite-mail-worker/1" },
      });
    } catch (e) {
      console.log("box unreachable", String(e));
      return;
    }
    if (r.status !== 200) { console.log("no reply, status", r.status); return; }
    const out = await r.text();
    try {
      await message.reply(new EmailMessage(message.to, message.from, out));
      console.log("replied");
      return;
    } catch (e) {
      console.log("reply refused", String(e));
    }
    if (!senderAuthenticated(message)) { console.log("not sent: sender domain did not authenticate the message"); return; }
    try {
      const res = await env.EMAIL.send(new EmailMessage("check@nota.lawyer", message.from, out));
      console.log("sent", res && res.messageId);
    } catch (e) {
      console.log("send failed", String(e));
    }
  },
};


