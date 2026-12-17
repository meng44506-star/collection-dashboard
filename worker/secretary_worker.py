# -*- coding: utf-8 -*-
"""عامل مريم: بيشتغل على GitHub Actions كل ~5 دقايق — بيبعت الرسائل المجدولة ويبلغك على واتساب بالرسائل الجديدة.
الإعدادات من متغيرات البيئة (GitHub Secrets): MS_TENANT, MS_CLIENT_ID, MS_CLIENT_SECRET, MS_REFRESH_TOKEN,
WA_PROVIDER, WA_TO, WA_APIKEY, WA_ACCOUNT_SID, WA_AUTH_TOKEN, WA_FROM_NUMBER, WA_TOKEN, WA_PHONE_NUMBER_ID."""
import datetime as dt
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from agents import maryam as M  # noqa: E402

MAX_ATTEMPTS = 3
MAX_ALERTS = 8


def run_once(graph, wa, schedule, state, now, own_address=""):
    """بترجّع (schedule, state, report). دالة نقية قابلة للاختبار (graph/wa ممكن يكونوا وهميين)."""
    report = {"sent": 0, "failed": 0, "alerts": 0, "errors": []}
    for it in M.due_items(schedule, now):
        try:
            graph.send_mail(it["to"], it.get("cc"), it["subject"], it["body"], html=it.get("html", False))
            it["status"], it["sent_at"], it["last_error"] = "sent", now.strftime("%Y-%m-%dT%H:%M:%SZ"), ""
            report["sent"] += 1
            if it.get("notify") and wa:
                _safe(wa.send, "✅ مريم: تم إرسال البريد «%s» إلى %s" % (it["subject"], "، ".join(it["to"])), report)
        except Exception as e:                       # noqa: BLE001
            it["attempts"] = it.get("attempts", 0) + 1
            it["last_error"] = str(e)[:300]
            if it["attempts"] >= MAX_ATTEMPTS:
                it["status"] = "failed"
                report["failed"] += 1
                if wa:
                    _safe(wa.send, "⚠️ مريم: فشل إرسال البريد «%s» بعد %d محاولات: %s" % (it["subject"], MAX_ATTEMPTS, it["last_error"][:120]), report)
            report["errors"].append(str(e)[:200])
    last = state.get("last_received")
    try:
        msgs = graph.list_inbox(top=25, since=last) if last else []
        if not last:                                  # أول تشغيل: نبدأ من دلوقتي من غير ما نغرقك برسائل قديمة
            state["last_received"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        new = sorted([m for m in msgs if m.get("received") and (not own_address or m.get("from", "").lower() != own_address.lower())],
                     key=lambda m: m["received"])
        for m in new[:MAX_ALERTS]:
            if wa:
                _safe(wa.send, M.alert_text(m), report)
            report["alerts"] += 1
        if len(new) > MAX_ALERTS and wa:
            _safe(wa.send, "📧 ومعاها %d رسائل جديدة تانية في Outlook." % (len(new) - MAX_ALERTS), report)
        if msgs:
            state["last_received"] = max(m["received"] for m in msgs if m.get("received"))
    except Exception as e:                           # noqa: BLE001
        report["errors"].append("inbox: %s" % str(e)[:200])
    return schedule, state, report


def _safe(fn, arg, report):
    try:
        fn(arg)
    except Exception as e:                           # noqa: BLE001
        report["errors"].append("whatsapp: %s" % str(e)[:200])


def _load(path, default):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def main():
    env = os.environ
    graph = M.Graph({"tenant": env.get("MS_TENANT", "common"), "client_id": env.get("MS_CLIENT_ID", ""),
                     "client_secret": env.get("MS_CLIENT_SECRET", ""), "refresh_token": env.get("MS_REFRESH_TOKEN", "")})
    wa = None
    if env.get("WA_PROVIDER"):
        wa = M.WhatsApp({"provider": env["WA_PROVIDER"], "to": env.get("WA_TO", ""), "apikey": env.get("WA_APIKEY", ""),
                         "account_sid": env.get("WA_ACCOUNT_SID", ""), "auth_token": env.get("WA_AUTH_TOKEN", ""),
                         "from_number": env.get("WA_FROM_NUMBER", ""), "token": env.get("WA_TOKEN", ""),
                         "phone_number_id": env.get("WA_PHONE_NUMBER_ID", "")})
    os.makedirs("data", exist_ok=True)
    schedule, state = _load("data/schedule.json", []), _load("data/state.json", {})
    schedule, state, rep = run_once(graph, wa, schedule, state, dt.datetime.now(dt.timezone.utc), env.get("MS_SENDER", ""))
    for path, data in (("data/schedule.json", schedule), ("data/state.json", state)):
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=1)
    print(json.dumps(rep, ensure_ascii=False))


if __name__ == "__main__":
    main()
