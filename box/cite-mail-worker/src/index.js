// check@nota.lawyer -> the box's citation checker -> one reply to the sender.
// Holds nothing: the raw message is passed to cite.nota.lawyer/api/email, which answers with the reply as raw MIME
// (200) or 204 when no answer must go out (auto-replies, lists, bounces, our own domain). Cloudflare only lets
// message.reply() answer the envelope sender of a message that passed DMARC, so a forged From never gets mail.
import { EmailMessage } from "cloudflare:email";

const MAX = 15 * 1024 * 1024;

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
    } catch (e) {
      console.log("reply refused", String(e));   // usually: the sender's domain has no valid DMARC
    }
  },
};
