# -*- coding: utf-8 -*-
"""صفحة Banking: بنك 3D فيه الموظفين الأربعة (مريم، عبقرينو، عمر، الديزاينر) + مكتب كل موظف."""
import datetime as dt
import json
import time

import streamlit as st

from agents import abqarino, designer, omar
from agents import maryam as M
from agents.llm import LLM, LLMError
from agents.store import GitHubStore, StoreError

EMPS = [("maryam", "مريم", "السكرتيرة التنفيذية", "✉️"), ("abqarino", "عبقرينو", "مهندس الأتمتة", "⚙️"),
        ("omar", "عمر", "كاتب المراسلات التنفيذية", "✍️"), ("designer", "الديزاينر", "التصميم والتحليل البصري", "🎨")]
NAMES = {e[0]: e[1] for e in EMPS}
SCHEDULE_FILE = "data/schedule.json"


# ---------------------------------------------------------------- مصانع الخدمات (من Secrets)
def get_llm(sec):
    c = sec("anthropic", {}) or {}
    try:
        return LLM(c.get("api_key", ""), c.get("model") or "claude-sonnet-5-5")
    except LLMError:
        return None


def get_graph(sec):
    return M.Graph(sec("outlook", {}) or {})


def get_wa(sec):
    return M.WhatsApp(sec("whatsapp", {}) or {})


def get_store(sec):
    c = sec("github_store", {}) or {}
    return GitHubStore(c.get("token", ""), c.get("repo", ""), c.get("branch", "master"))


def available(sec):
    """حالة كل خدمة (✅/❌) من غير ما نتصل بحاجة."""
    out = {}
    for key, fn in (("outlook", get_graph), ("whatsapp", get_wa), ("store", get_store)):
        try:
            fn(sec)
            out[key] = True
        except (M.MaryamError, StoreError):
            out[key] = False
    out["llm"] = get_llm(sec) is not None
    return out


# ---------------------------------------------------------------- منطق العمل (من غير واجهة، قابل للاختبار)
def set_status(who, state, text=""):
    st.session_state.setdefault("bank_status", {})[who] = {"state": state, "text": text, "t": time.time()}


def statuses():
    now, out = time.time(), {}
    for k, v in (st.session_state.get("bank_status") or {}).items():
        if v["state"] == "done" and now - v["t"] > 90:
            continue
        out[k] = {"state": v["state"], "text": v.get("text", "")}
    return out


def flash(kind, msg):
    st.session_state["bank_flash"] = (kind, msg)


def notify_done(sec, who, text):
    """مريم بتبلّغك على واتساب لما موظف يخلّص مهمة (لو واتساب مفعّل ومعلّم عليه)."""
    if not st.session_state.get("bank_notify", True):
        return ""
    try:
        get_wa(sec).send("✅ %s أنهى المهمة: %s" % (NAMES.get(who, who), text))
        return "وتم إبلاغك على واتساب."
    except M.MaryamError:
        return ""


def send_email(graph, wa, project, to_text, cc_text, subject, body, html=False, notify=False):
    to, bad1 = M.parse_addresses(to_text)
    cc, bad2 = M.parse_addresses(cc_text)
    if bad1 or bad2:
        raise M.MaryamError("عناوين غير صحيحة: %s" % "، ".join(bad1 + bad2))
    subj = M.make_subject(project, subject)
    graph.send_mail(to, cc, subj, body, html=html)
    if notify and wa:
        wa.send("✅ مريم: تم إرسال البريد «%s» إلى %s" % (subj, "، ".join(to)))
    return subj, to


def schedule_email(store, project, to_text, cc_text, subject, body, send_at_local, tz, html=False, notify=True):
    to, bad1 = M.parse_addresses(to_text)
    cc, bad2 = M.parse_addresses(cc_text)
    if bad1 or bad2 or not to:
        raise M.MaryamError("راجع عناوين البريد (To/CC).")
    if not (subject or "").strip():
        raise M.MaryamError("اكتب موضوع الرسالة.")
    when = send_at_local.replace(tzinfo=tz).astimezone(dt.timezone.utc)
    if when <= dt.datetime.now(dt.timezone.utc):
        raise M.MaryamError("وقت الجدولة لازم يكون في المستقبل.")
    item = M.new_item(to, cc, M.make_subject(project, subject), body, when, html=html, notify=notify)
    store.update(SCHEDULE_FILE, lambda cur: list(cur) + [item], [], "maryam: schedule %s" % item["id"])
    return item


# ---------------------------------------------------------------- الواجهة
def render(sec, bank_comp, logo="", me_name="", tz_hours=3, home_view=None):
    tz = dt.timezone(dt.timedelta(hours=tz_hours))
    sel = st.session_state.get("bank_sel", "maryam")
    svc = available(sec)
    inbox = st.session_state.get("bank_inbox") or []
    badges = {"maryam": sum(1 for m in inbox if not m.get("read"))}
    if home_view and st.button("🏠 الرئيسية"):
        st.session_state["pending_nav"] = home_view
        st.rerun()
    st.markdown("<h2 style='margin:0'>🏦 Banking — بنك إجادة الدولي</h2>", unsafe_allow_html=True)
    st.caption("بنك افتراضي بموظفين AI: اضغط على أي موظف داخل البنك (أو اخترهم من تحت) لتفتح مكتبه وتديله مهمة.")
    val = bank_comp(payload={"height": 690, "statuses": statuses(), "badges": badges, "selected": sel, "logo": logo}, key="bank3d", default=None)
    if isinstance(val, dict) and val.get("type") == "select" and val.get("t") != st.session_state.get("bank_evt"):
        st.session_state["bank_evt"] = val["t"]
        if val.get("id") in NAMES:
            sel = st.session_state["bank_sel"] = val["id"]
    ids = [e[0] for e in EMPS]
    pick = st.radio("مكتب الموظف", ids, index=ids.index(sel), horizontal=True, label_visibility="collapsed",
                    format_func=lambda k: "%s %s — %s" % ([e[3] for e in EMPS if e[0] == k][0], NAMES[k], [e[2] for e in EMPS if e[0] == k][0]))
    if pick != sel:
        st.session_state["bank_sel"] = pick
        st.rerun()
    st.toggle("📲 مريم تبلّغني على واتساب لما أي موظف يخلّص مهمة", value=st.session_state.get("bank_notify", True), key="bank_notify") \
        if hasattr(st, "toggle") else None
    fl = st.session_state.pop("bank_flash", None)
    if fl:
        getattr(st, fl[0])(fl[1])
    st.divider()
    {"maryam": panel_maryam, "abqarino": panel_abqarino, "omar": panel_omar, "designer": panel_designer}[sel](sec, svc, tz)


def _need(svc, key, msg):
    if not svc.get(key):
        st.warning(msg)
        return False
    return True


# ---------------------------------------------------------------- مريم
def panel_maryam(sec, svc, tz):
    st.subheader("✉️ مريم — السكرتيرة التنفيذية")
    c = st.columns(4)
    c[0].metric("Outlook", "✅ مربوط" if svc["outlook"] else "❌ غير مربوط")
    c[1].metric("واتساب", "✅ مربوط" if svc["whatsapp"] else "❌ غير مربوط")
    c[2].metric("جدولة دائمة", "✅ جاهزة" if svc["store"] else "❌ غير جاهزة")
    c[3].metric("Claude", "✅" if svc["llm"] else "— اختياري")
    t_send, t_in, t_sched, t_set = st.tabs(["✍️ إنشاء وإرسال", "📥 الوارد", "🗓️ المجدولة", "🔧 الربط والإعداد"])
    with t_send:
        pre = st.session_state.pop("maryam_prefill", None) or {}
        if pre:
            st.info("📨 وصلتني مسودة من عمر. راجعها وحدد المستلمين.")
        project = st.text_input("المشروع / الموضوع العام (اختياري — بيتضاف أول الموضوع)", value=pre.get("project", ""))
        a, b = st.columns(2)
        to = a.text_input("إلى (To) — افصل بـ ; أو ,")
        cc = b.text_input("نسخة (CC)")
        subject = st.text_input("الموضوع", value=pre.get("subject", ""))
        body = st.text_area("نص الرسالة", value=pre.get("body", ""), height=230)
        html = st.checkbox("الرسالة بصيغة HTML", value=False)
        mode = st.radio("متى أبعتها؟", ["الآن", "في وقت أحدده"], horizontal=True)
        when = None
        if mode == "في وقت أحدده":
            d1, d2 = st.columns(2)
            when = dt.datetime.combine(d1.date_input("التاريخ", value=dt.datetime.now(tz).date()),
                                       d2.time_input("الوقت (UTC%+d)" % int(tz.utcoffset(None).total_seconds() // 3600), value=dt.time(9, 0)))
        notify = st.checkbox("أبلّغك على واتساب بعد الإرسال", value=True)
        if st.button("📤 أرسل الآن" if when is None else "🗓️ جدول الرسالة", type="primary"):
            set_status("maryam", "working", "إرسال بريد")
            try:
                if when is None:
                    if _need(svc, "outlook", "اربط Outlook الأول (تبويب الربط والإعداد)."):
                        subj, rcpt = send_email(get_graph(sec), get_wa(sec) if (notify and svc["whatsapp"]) else None, project, to, cc, subject, body, html, notify)
                        set_status("maryam", "done", subj)
                        flash("success", "تم إرسال «%s» إلى %s ✅" % (subj, "، ".join(rcpt)))
                        st.rerun()
                else:
                    if _need(svc, "store", "الجدولة الدائمة محتاجة [github_store] في Secrets (تبويب الربط والإعداد)."):
                        it = schedule_email(get_store(sec), project, to, cc, subject, body, when, tz, html, notify)
                        set_status("maryam", "done", "جدولة")
                        flash("success", "اتجدولت الرسالة «%s» لوقت %s. عامل مريم على GitHub هيبعتها." % (it["subject"], when.strftime("%Y-%m-%d %H:%M")))
                        st.rerun()
                set_status("maryam", "idle")
            except (M.MaryamError, StoreError) as e:
                set_status("maryam", "idle")
                st.error(str(e))
    with t_in:
        if st.button("🔄 تحديث الوارد"):
            if _need(svc, "outlook", "اربط Outlook الأول."):
                try:
                    st.session_state["bank_inbox"] = get_graph(sec).list_inbox(top=15)
                    st.rerun()
                except M.MaryamError as e:
                    st.error(str(e))
        msgs = st.session_state.get("bank_inbox") or []
        if msgs:
            st.dataframe([{"": "🔵" if not m["read"] else "", "من": m["from_name"] or m["from"], "الموضوع": m["subject"],
                           "الوقت": m["received"], "معاينة": m["preview"]} for m in msgs], hide_index=True)
            if svc["whatsapp"] and st.button("📲 ابعتلي ملخص آخر الرسائل غير المقروءة على واتساب"):
                try:
                    un = [m for m in msgs if not m["read"]][:5] or msgs[:3]
                    get_wa(sec).send("📬 ملخص الوارد:\n" + "\n".join("• %s — %s" % (m["from_name"] or m["from"], m["subject"]) for m in un))
                    st.success("تم الإرسال على واتساب.")
                except M.MaryamError as e:
                    st.error(str(e))
        else:
            st.caption("اضغط تحديث الوارد. التنبيه التلقائي بالرسائل الجديدة بيتم عن طريق عامل مريم على GitHub (تبويب الربط).")
    with t_sched:
        if not svc["store"]:
            st.info("فعّل [github_store] عشان الرسائل المجدولة تتحفظ وتتبعت حتى لو التطبيق نايم.")
        else:
            try:
                items, _ = get_store(sec).get(SCHEDULE_FILE)
            except StoreError as e:
                items = None
                st.error(str(e))
            items = items or []
            if items:
                st.dataframe([{"المعرّف": i["id"], "الحالة": {"pending": "⏳ منتظرة", "sent": "✅ اتبعتت", "failed": "❌ فشلت"}.get(i["status"], i["status"]),
                               "الموضوع": i["subject"], "إلى": "، ".join(i["to"]), "الموعد (UTC)": i["send_at"], "خطأ": i.get("last_error", "")} for i in items], hide_index=True)
                pend = [i["id"] for i in items if i["status"] == "pending"]
                if pend:
                    cid = st.selectbox("إلغاء رسالة منتظرة", pend)
                    if st.button("🗑️ إلغاء"):
                        get_store(sec).update(SCHEDULE_FILE, lambda cur: [i for i in cur if i["id"] != cid], [], "maryam: cancel %s" % cid)
                        st.rerun()
            else:
                st.caption("مفيش رسائل مجدولة.")
    with t_set:
        st.markdown(SETUP_MARYAM)
        x1, x2 = st.columns(2)
        if x1.button("🧪 اختبار Outlook"):
            try:
                n = len(get_graph(sec).list_inbox(top=1))
                st.success("Outlook شغال ✅ (قدرت أقرا الوارد).")
            except M.MaryamError as e:
                st.error(str(e))
        if x2.button("🧪 اختبار واتساب"):
            try:
                get_wa(sec).send("✅ مريم: اختبار الربط ناجح.")
                st.success("اتبعتت رسالة تجربة على واتساب.")
            except M.MaryamError as e:
                st.error(str(e))


SETUP_MARYAM = """
**1) Outlook (Microsoft Graph)** — مرة واحدة:
1. افتح <https://entra.microsoft.com> ← **App registrations** ← **New registration** (اسم: Ejada Maryam) ← Accounts in any org + personal ← Redirect: **Public client** `https://login.microsoftonline.com/common/oauth2/nativeclient`.
2. من **API permissions** ضيف (Delegated): `Mail.Send` و`Mail.Read` و`offline_access`. وفي **Authentication** فعّل **Allow public client flows = Yes**.
3. على جهازك: `python tools/get_outlook_token.py <CLIENT_ID>` وسجّل دخول بحساب Outlook بتاعك، وانسخ الـ refresh token.
4. حطهم في Secrets: `[outlook] client_id` و`refresh_token` (و`tenant` لو شركتك، وإلا `common`).

**2) واتساب** (اختار واحد في `[whatsapp] provider`): `callmebot` (الأبسط، لرقمك الشخصي)، أو `twilio`، أو `meta` (WhatsApp Cloud API).

**3) الجدولة والتنبيه بالرسائل الجديدة وأنت بره التطبيق:** عامل مريم بيشتغل على **GitHub Actions** (ملف `.github/workflows/secretary.yml`).
ضيف نفس القيم في **GitHub ← Settings ← Secrets and variables ← Actions**: `MS_CLIENT_ID`, `MS_REFRESH_TOKEN`, `MS_CLIENT_SECRET` (لو عندك), `MS_TENANT`, `MS_SENDER` (إيميلك), `WA_PROVIDER`, `WA_TO`, وباقي مفاتيح واتساب.
وفي Secrets التطبيق ضيف `[github_store] token/repo/branch` (توكن بصلاحية Contents: write على الريبو ده فقط).
"""


# ---------------------------------------------------------------- عمر
def panel_omar(sec, svc, tz):
    st.subheader("✍️ عمر — كاتب المراسلات التنفيذية")
    st.caption("قوله هدف الرسالة ووصفها، وهو يديك صياغة احترافية جاهزة. بعدها تبعتها لمريم تبعتها.")
    if not svc["llm"]:
        st.info("مفتاح Claude مش مفعّل: هديك صياغة قالب بسيطة. فعّل [anthropic] api_key في Secrets لصياغة ذكية.")
    a, b = st.columns(2)
    goal = a.text_input("هدف الرسالة", placeholder="مثال: طلب اجتماع لمراجعة محفظة بنك الرياض")
    rec = b.text_input("المستلم / منصبه", placeholder="مثال: مدير الائتمان")
    desc = st.text_area("وصف الرسالة (اكتب النقاط اللي عايزها)", height=130)
    c1, c2, c3, c4 = st.columns(4)
    tone = c1.selectbox("النبرة", ["رسمي", "ودّي مهني", "حازم", "اعتذار مهذب", "متابعة لطيفة"])
    lang = c2.radio("اللغة", ["ar", "en"], format_func=lambda x: "العربية" if x == "ar" else "English", horizontal=True)
    length = c3.selectbox("الطول", ["قصير", "متوسط", "مفصّل"], index=1)
    project = c4.text_input("المشروع (اختياري)")
    if st.button("✨ اكتب لي الصياغة", type="primary"):
        set_status("omar", "working", "صياغة بريد")
        try:
            with st.spinner("عمر بيكتب…"):
                d = omar.draft_email(get_llm(sec), goal, desc, lang, tone, rec, length, sender=st.session_state.get("user", ""), project=project)
            d["project"] = project
            st.session_state["omar_draft"] = d
            set_status("omar", "done", goal)
            extra = notify_done(sec, "omar", goal or "صياغة بريد")
            flash("success", "جاهزة ✅ %s" % extra)
            st.rerun()
        except (ValueError, LLMError) as e:
            set_status("omar", "idle")
            st.error(str(e))
    d = st.session_state.get("omar_draft")
    if d:
        st.markdown("#### المسودة %s" % ("(Claude)" if d.get("source") == "claude" else "(قالب)"))
        d["subject"] = st.text_input("الموضوع المقترح", value=d["subject"], key="omar_subj")
        d["body"] = st.text_area("نص الرسالة", value=d["body"], height=280, key="omar_body")
        st.download_button("⬇️ حمّل النص", ("الموضوع: %s\n\n%s" % (d["subject"], d["body"])).encode("utf-8"), "email_draft.txt")
        if st.button("📨 ابعتها لمريم عشان تجهّزها للإرسال"):
            st.session_state["maryam_prefill"] = {"subject": d["subject"], "body": d["body"], "project": d.get("project", "")}
            st.session_state["bank_sel"] = "maryam"
            st.rerun()


# ---------------------------------------------------------------- عبقرينو
def panel_abqarino(sec, svc, tz):
    st.subheader("⚙️ عبقرينو — مهندس الأتمتة")
    st.caption("اوصفله أي عملية عايز تتأتمت، وهو يصمّم لك الخطة وملف GitHub Actions وسكربت جاهز للتعديل.")
    if not svc["llm"]:
        st.info("بدون مفتاح Claude هيطلع لك هيكل مبدئي بس. فعّل [anthropic] api_key للخطة التفصيلية.")
    req = st.text_area("إيه الأتمتة اللي عايزها؟", height=140,
                       placeholder="مثال: كل يوم الساعة 7 الصبح اسحب سدادات أمس من Odoo، اعمل تقرير PDF، وابعته على إيميل المدير وبلّغني على واتساب.")
    if st.button("🧠 صمّم الأتمتة", type="primary"):
        set_status("abqarino", "working", "تصميم أتمتة")
        try:
            with st.spinner("عبقرينو بيفكر…"):
                st.session_state["abq_plan"] = abqarino.plan_automation(get_llm(sec), req)
            set_status("abqarino", "done", (st.session_state["abq_plan"].get("title") or "")[:40])
            flash("success", "الخطة جاهزة ✅ %s" % notify_done(sec, "abqarino", "تصميم أتمتة"))
            st.rerun()
        except (ValueError, LLMError) as e:
            set_status("abqarino", "idle")
            st.error(str(e))
    p = st.session_state.get("abq_plan")
    if p:
        st.markdown("### %s" % p.get("title", ""))
        st.write(p.get("summary", ""))
        t = p.get("trigger") or {}
        st.info("⏱️ التشغيل: %s — %s %s" % (t.get("type", ""), t.get("detail", ""), ("(cron: %s)" % t["cron"]) if t.get("cron") else ""))
        st.markdown("**الخطوات**")
        st.dataframe([{"#": s.get("n"), "الإجراء": s.get("action"), "النظام": s.get("system"), "تفاصيل": s.get("details")} for s in p.get("steps", [])], hide_index=True)
        c1, c2 = st.columns(2)
        c1.markdown("**🔑 الصلاحيات/المفاتيح المطلوبة**\n" + "\n".join("- %s" % x for x in p.get("required_access", [])) or "—")
        c2.markdown("**⚠️ ملاحظات ومخاطر**\n" + "\n".join("- %s" % x for x in p.get("risks", [])) or "—")
        st.caption("الجهد المتوقع: %s" % p.get("effort", "—"))
        d1, d2, d3 = st.columns(3)
        d1.download_button("⬇️ workflow.yml", abqarino.workflow_yaml(p).encode("utf-8"), "automation.yml")
        d2.download_button("⬇️ سكربت Python", abqarino.script_stub(p).encode("utf-8"), "automation.py")
        d3.download_button("⬇️ الخطة JSON", json.dumps(p, ensure_ascii=False, indent=1).encode("utf-8"), "plan.json")
        st.caption("عبقرينو بيصمّم ويجهّز الملفات؛ التنفيذ الفعلي بيتم لما ترفع الملفات على الريبو وتضيف المفاتيح في GitHub Secrets.")


# ---------------------------------------------------------------- الديزاينر
def panel_designer(sec, svc, tz):
    st.subheader("🎨 الديزاينر — التحليل والعرض البصري")
    st.caption("ابعتله شيت، وهو يحلّله ويطلّع كل معلومة في شارت لوحدها + شرح وملخص، ويجهّز لك PDF وExcel.")
    up = st.file_uploader("ارفع شيت (Excel أو CSV)", type=["xlsx", "xls", "csv"])
    if up is None:
        st.session_state.pop("des_res", None)
        st.info("ارفع الشيت وأنا أبدأ. (ربط Canva التلقائي مش متاح بدون حساب مؤسسي — بدّله بتصدير PDF/Excel، وتقدر ترفع الصور لـ Canva.)")
        return
    data = up.getvalue()
    sheets = designer.list_sheets(data, up.name)
    sheet = st.selectbox("الشيت", sheets) if len(sheets) > 1 else (sheets[0] if sheets else None)
    a, b, c = st.columns(3)
    title = a.text_input("عنوان التقرير", value="تقرير تحليل البيانات")
    n = b.slider("أقصى عدد شارتات", 3, 10, 8)
    polish = c.checkbox("تحسين صياغة الشرح بـ Claude", value=False, disabled=not svc["llm"])
    if st.button("🎨 حلّل وصمّم", type="primary"):
        set_status("designer", "working", "تحليل شيت")
        try:
            with st.spinner("الديزاينر بيحلل ويرسم…"):
                df = designer.read_table(data, up.name, sheet)
                ins = designer.build_insights(df, n)
                if not ins:
                    raise ValueError("ماقدرتش أطلّع معلومات من الشيت ده (بيانات قليلة أو مفيش أعمدة مناسبة).")
                if polish:
                    ins = designer.polish(get_llm(sec), ins)
                total = len(ins) + 2
                st.session_state["des_res"] = {"title": title, "df_rows": len(df), "ins": ins, "summary": designer.summary(df, ins, title),
                                               "pdf": designer.make_pdf(df, ins, title), "xlsx": designer.make_excel(df, ins, title),
                                               "pngs": [designer.png_of(x, i + 2, total) for i, x in enumerate(ins)]}
            set_status("designer", "done", title)
            flash("success", "التقرير جاهز ✅ %s" % notify_done(sec, "designer", title))
            st.rerun()
        except Exception as e:                                          # noqa: BLE001
            set_status("designer", "idle")
            st.error("تعذّر التحليل: %s" % str(e)[:300])
    r = st.session_state.get("des_res")
    if r:
        cols = st.columns(len(r["summary"]["kpis"]))
        for col, (lab, val) in zip(cols, r["summary"]["kpis"]):
            col.metric(lab, val)
        d1, d2 = st.columns(2)
        d1.download_button("⬇️ حمّل التقرير PDF", r["pdf"], "report.pdf", "application/pdf")
        d2.download_button("⬇️ حمّل Excel (بيانات + شارتات)", r["xlsx"], "report.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        for ins, png in zip(r["ins"], r["pngs"]):
            st.image(png)
            st.markdown("**%s** — %s\n\n%s" % (ins["title"], ins["headline"], "\n".join("- %s" % x for x in ins["explain"])))
            st.divider()
