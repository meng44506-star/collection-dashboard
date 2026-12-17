# -*- coding: utf-8 -*-
"""مريم — السكرتيرة التنفيذية: Outlook (Microsoft Graph) + تنبيهات واتساب + جدولة الرسائل."""
import base64
import datetime as dt
import re
import time

from .http import call, HttpError

EMAIL_RE = re.compile(r"^[^@\s,;]+@[^@\s,;]+\.[^@\s,;]+$")
GRAPH = "https://graph.microsoft.com/v1.0"
SCOPES = "https://graph.microsoft.com/Mail.Send https://graph.microsoft.com/Mail.Read offline_access"


class MaryamError(Exception):
    pass


def parse_addresses(text):
    """"a@x.com; b@y.com, c@z.com" -> (valid list, invalid list)"""
    items = [p.strip() for p in re.split(r"[;,\s]+", text or "") if p.strip()]
    ok = [p for p in items if EMAIL_RE.match(p)]
    bad = [p for p in items if not EMAIL_RE.match(p)]
    return list(dict.fromkeys(ok)), bad


def make_subject(project, subject):
    project, subject = (project or "").strip(), (subject or "").strip()
    if project and not subject.lower().startswith("[%s]" % project.lower()):
        return ("[%s] %s" % (project, subject)).strip()
    return subject


def _iso(d):
    return d.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(s):
    return dt.datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)


class Graph:
    """عميل Outlook عبر Microsoft Graph (إرسال + قراءة الوارد)."""

    def __init__(self, cfg, token_url=None, base=GRAPH, timeout=30):
        cfg = dict(cfg or {})
        miss = [k for k in ("client_id", "refresh_token") if not str(cfg.get(k, "")).strip()]
        if miss:
            raise MaryamError("إعدادات Outlook ناقصة في Secrets: %s" % ", ".join(miss))
        self.cfg, self.base, self.timeout = cfg, base, timeout
        self.token_url = token_url or "https://login.microsoftonline.com/%s/oauth2/v2.0/token" % (cfg.get("tenant") or "common")
        self._tok, self._exp, self._refresh = None, 0, str(cfg["refresh_token"]).strip()
        self._secrets = [str(cfg.get("client_secret", "")), self._refresh]

    def token(self):
        if self._tok and time.time() < self._exp - 60:
            return self._tok
        form = {"client_id": self.cfg["client_id"], "grant_type": "refresh_token", "refresh_token": self._refresh, "scope": SCOPES}
        if str(self.cfg.get("client_secret", "")).strip():
            form["client_secret"] = self.cfg["client_secret"]
        try:
            _, r = call("POST", self.token_url, form=form, timeout=self.timeout, scrub=self._secrets)
        except HttpError as e:
            raise MaryamError("فشل تسجيل الدخول لـ Outlook: %s" % e)
        if not isinstance(r, dict) or "access_token" not in r:
            raise MaryamError("رد غير متوقع من Microsoft عند طلب التوكن.")
        self._tok, self._exp = r["access_token"], time.time() + int(r.get("expires_in", 3600))
        self._refresh = r.get("refresh_token") or self._refresh
        self._secrets += [self._tok, self._refresh]
        return self._tok

    def _h(self):
        return {"Authorization": "Bearer " + self.token()}

    def send_mail(self, to, cc=None, subject="", body="", html=False, importance="normal"):
        if not to:
            raise MaryamError("لازم مستلم واحد على الأقل (To).")
        if not (subject or "").strip():
            raise MaryamError("اكتب موضوع الرسالة.")
        msg = {"subject": subject, "importance": importance,
               "body": {"contentType": "HTML" if html else "Text", "content": body},
               "toRecipients": [{"emailAddress": {"address": a}} for a in to],
               "ccRecipients": [{"emailAddress": {"address": a}} for a in (cc or [])]}
        try:
            call("POST", self.base + "/me/sendMail", headers=self._h(), json_body={"message": msg, "saveToSentItems": True},
                 timeout=self.timeout, scrub=self._secrets)
        except HttpError as e:
            raise MaryamError("تعذّر إرسال البريد: %s" % e)
        return True

    def list_inbox(self, top=15, since=None):
        params = {"$top": str(top), "$orderby": "receivedDateTime desc",
                  "$select": "id,subject,from,receivedDateTime,isRead,bodyPreview"}
        if since:
            params["$filter"] = "receivedDateTime gt %s" % since
        try:
            _, r = call("GET", self.base + "/me/mailFolders/inbox/messages", headers=self._h(), params=params,
                        timeout=self.timeout, scrub=self._secrets)
        except HttpError as e:
            raise MaryamError("تعذّر قراءة الوارد: %s" % e)
        out = []
        for m in (r or {}).get("value", []):
            f = ((m.get("from") or {}).get("emailAddress") or {})
            out.append({"id": m.get("id"), "subject": m.get("subject") or "(بدون موضوع)", "from_name": f.get("name") or "",
                        "from": f.get("address") or "", "received": m.get("receivedDateTime"), "read": bool(m.get("isRead")),
                        "preview": (m.get("bodyPreview") or "")[:200]})
        return out


class WhatsApp:
    """إرسال إشعارات واتساب. الـ providers: callmebot (بسيط ومجاني)، twilio، meta (WhatsApp Cloud API)."""

    def __init__(self, cfg, timeout=20):
        cfg = dict(cfg or {})
        self.p = (cfg.get("provider") or "").lower().strip()
        self.cfg, self.timeout = cfg, timeout
        need = {"callmebot": ("to", "apikey"), "twilio": ("to", "account_sid", "auth_token", "from_number"),
                "meta": ("to", "token", "phone_number_id")}
        if self.p not in need:
            raise MaryamError("whatsapp.provider لازم يكون: callmebot أو twilio أو meta.")
        miss = [k for k in need[self.p] if not str(cfg.get(k, "")).strip()]
        if miss:
            raise MaryamError("إعدادات واتساب ناقصة في Secrets: %s" % ", ".join(miss))
        self._secrets = [str(cfg.get(k, "")) for k in ("apikey", "auth_token", "token")]

    def send(self, text):
        c, text = self.cfg, str(text)[:1500]
        try:
            if self.p == "callmebot":
                call("GET", c.get("_base", "https://api.callmebot.com/whatsapp.php"),
                     params={"phone": c["to"], "text": text, "apikey": c["apikey"]}, timeout=self.timeout, scrub=self._secrets)
            elif self.p == "twilio":
                auth = base64.b64encode(("%s:%s" % (c["account_sid"], c["auth_token"])).encode()).decode()
                base = c.get("_base", "https://api.twilio.com")
                call("POST", "%s/2010-04-01/Accounts/%s/Messages.json" % (base, c["account_sid"]),
                     headers={"Authorization": "Basic " + auth},
                     form={"From": "whatsapp:" + c["from_number"], "To": "whatsapp:" + c["to"], "Body": text},
                     timeout=self.timeout, scrub=self._secrets)
            else:
                base = c.get("_base", "https://graph.facebook.com/v20.0")
                call("POST", "%s/%s/messages" % (base, c["phone_number_id"]), headers={"Authorization": "Bearer " + c["token"]},
                     json_body={"messaging_product": "whatsapp", "to": re.sub(r"\D", "", c["to"]), "type": "text", "text": {"body": text}},
                     timeout=self.timeout, scrub=self._secrets)
        except HttpError as e:
            raise MaryamError("تعذّر إرسال واتساب: %s" % e)
        return True


# ---------------------------------------------------------------- الجدولة (دوال نقية)
def new_item(to, cc, subject, body, send_at, html=False, notify=True, now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    return {"id": "m%d%03d" % (int(now.timestamp()), int(now.microsecond / 1000)), "to": list(to), "cc": list(cc or []),
            "subject": subject, "body": body, "html": bool(html), "notify": bool(notify), "send_at": _iso(send_at),
            "status": "pending", "attempts": 0, "last_error": "", "created": _iso(now)}


def due_items(items, now):
    return [i for i in items if i.get("status") == "pending" and parse_iso(i["send_at"]) <= now]


def alert_text(msg):
    who = msg.get("from_name") or msg.get("from") or "مجهول"
    return "📧 رسالة جديدة في Outlook\nمن: %s\nالموضوع: %s\n%s" % (who, msg.get("subject"), (msg.get("preview") or "")[:120])
