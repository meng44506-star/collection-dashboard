# -*- coding: utf-8 -*-
"""
لوحة التحصيل — تطبيق Streamlit
- تسجيل دخول لكل مستخدم + صلاحيات لكل بنك (المدير بس هو اللي يعدّل الصلاحيات من Secrets).
- مفتاح Odoo API محفوظ في Streamlit Secrets فقط (مش في GitHub ولا في المتصفح).
- تحديث تلقائي يومي (أول زيارة بعد موعد التحديث) + زر تحديث يدوي حسب الصلاحية.
"""
import json
import os
import time
import datetime as dt
from collections.abc import Mapping

import streamlit as st
import streamlit.components.v1 as components

import core

st.set_page_config(page_title="لوحة التحصيل", page_icon="📊", layout="wide", initial_sidebar_state="expanded")
HERE = os.path.dirname(os.path.abspath(__file__))
BN = {"RIB": "بنك الرياض (RIB)", "SAB": "بنك ساب (SAB)"}

st.markdown("""<style>
#MainMenu{visibility:hidden} footer{visibility:hidden}
[data-testid="stSidebar"] *, .stMarkdown, .stAlert, label, .stCaption, h1, h2, h3 {direction:rtl; text-align:right}
</style>""", unsafe_allow_html=True)


# ----------------------------------------------------------------- إعدادات
def _plain(x):
    if isinstance(x, Mapping):
        return {str(k): _plain(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_plain(v) for v in x]
    return x


def secret(name, default=None):
    try:
        return _plain(st.secrets[name]) if name in st.secrets else default
    except Exception:          # مفيش ملف Secrets أصلاً
        return default


def app_cfg():
    a = secret("app", {}) or {}
    rt = str(a.get("refresh_time", "06:00"))
    return {
        "refresh_time": rt if core.valid_hhmm(rt) else "06:00",
        "banks": [str(b) for b in a.get("banks", ["RIB", "SAB"])],
        "prune": bool(a.get("prune", True)),
        "height": int(a.get("height", 1000)),
        "session_hours": float(a.get("session_hours", 12)),
        "tz": core.get_tz(a.get("tz_hours", 3)),
    }


def load_users():
    out = {}
    for k, v in (secret("users", {}) or {}).items():
        if isinstance(v, dict) and v.get("salt") and v.get("hash"):
            v["banks"] = [str(b) for b in (v.get("banks") or [])]
            out[core.norm_user(k)] = v
    return out


@st.cache_resource
def get_hub():
    return core.Hub()


@st.cache_data(show_spinner=False)
def load_html():
    with open(os.path.join(HERE, "dashboard.html"), encoding="utf-8") as fh:
        return fh.read()


HUB = get_hub()
C = app_cfg()
U = load_users()


# ----------------------------------------------------------------- أدوات الواجهة
def user_block_form(prefix, all_banks):
    """نموذج توليد بلوك مستخدم جديد/معدّل (للمدير وللإعداد الأول)."""
    with st.form(prefix + "_form"):
        name = st.text_input("اسم المستخدم (إنجليزي صغير وأرقام فقط)")
        pw = st.text_input("كلمة المرور (%d حروف على الأقل)" % core.MIN_PW_LEN, type="password")
        admin = st.checkbox("مدير (كل البنوك + وضع التجربة + إدارة المستخدمين)", value=(prefix == "first"))
        banks = st.multiselect("البنوك المسموحة", all_banks, default=all_banks if prefix == "first" else [])
        can = st.checkbox("يقدر يعمل تحديث يدوي من Odoo", value=True)
        off = st.checkbox("حساب معطّل (ما يقدرش يدخل)", value=False)
        go = st.form_submit_button("توليد البلوك")
    if go:
        try:
            blk = core.build_user_block(name, pw, banks, admin=admin, can_refresh=can, disabled=off)
        except ValueError as e:
            st.error(str(e))
            return
        st.success("تمام. الصق البلوك ده في Streamlit ← Manage app ← Settings ← Secrets ثم Save. "
                   "لو المستخدم موجود قبل كده امسح بلوكه القديم واستبدله بالجديد.")
        st.code(blk, language="toml")
        st.caption("كلمة المرور نفسها مش بتتخزن في أي مكان، بس الـ hash بتاعها.")


def wait_page(key, bank):
    st.markdown("### ⏳ جاري تحديث بيانات %s من Odoo" % BN.get(bank, bank))
    st.caption("ممكن ياخد دقايق حسب حجم البيانات. ممكن تسيب الصفحة مفتوحة وهتتحمّل لوحدها.")
    bar, txt = st.progress(0.0), st.empty()
    while HUB.running(key):
        j = HUB.job(key)
        done, total = int(j.get("done") or 0), int(j.get("total") or 0)
        bar.progress(min(1.0, done / total) if total else 0.0)
        txt.caption("تم سحب %s من %s" % (format(done, ","), format(total, ",") if total else "…"))
        time.sleep(1.5)
    st.session_state.pop("waiting", None)
    st.rerun()


# ----------------------------------------------------------------- الإعداد الأول (مفيش مستخدمين)
if not U:
    st.markdown("<h2 style='text-align:center'>📊 لوحة التحصيل — الإعداد الأول</h2>", unsafe_allow_html=True)
    st.info("لسه مفيش مستخدمين متسجلين. اعمل أول حساب مدير من هنا، وانسخ البلوك الناتج في Streamlit Secrets.")
    user_block_form("first", C["banks"])
    st.stop()

# ----------------------------------------------------------------- تسجيل الدخول
def current_user():
    name = st.session_state.get("user")
    if not name:
        return None, None
    rec = U.get(name)
    expired = time.time() - st.session_state.get("login_at", 0) > C["session_hours"] * 3600
    if not rec or rec.get("disabled") or expired:
        st.session_state.clear()
        return None, None
    return name, rec


me_name, me = current_user()
if not me:
    st.markdown("<h2 style='text-align:center'>📊 لوحة التحصيل</h2>", unsafe_allow_html=True)
    with st.form("login"):
        u_in = st.text_input("اسم المستخدم")
        p_in = st.text_input("كلمة المرور", type="password")
        ok = st.form_submit_button("دخول")
    if ok:
        left = HUB.locked_for(u_in)
        if left:
            st.error("محاولات كتير غلط. جرّب بعد %d دقيقة." % (left // 60 + 1))
        elif core.verify_user(U, u_in, p_in):
            HUB.login_ok(core.norm_user(u_in))
            st.session_state.update(user=core.norm_user(u_in), login_at=time.time())
            st.rerun()
        else:
            HUB.login_failed(u_in)
            st.error("اسم المستخدم أو كلمة المرور غلط.")
    st.stop()

admin = bool(me.get("admin"))
banks = core.user_banks(me, C["banks"])

# ----------------------------------------------------------------- الشريط الجانبي
with st.sidebar:
    st.markdown("### 👤 %s%s" % (me_name, " (مدير)" if admin else ""))
    if st.button("خروج"):
        HUB.audit(me_name, "logout")
        st.session_state.clear()
        st.rerun()
    st.divider()
    views = ["📊 لوحة التحصيل"] + (["👥 إدارة المستخدمين", "🔌 حالة النظام والاتصال", "📜 سجل النشاط"] if admin else [])
    view = st.radio("القسم", views) if len(views) > 1 else views[0]

# ----------------------------------------------------------------- أقسام المدير
if admin and view != views[0]:
    if view == views[1]:
        st.header("👥 إدارة المستخدمين")
        st.caption("الصلاحيات محفوظة في Streamlit Secrets وانت بس اللي تقدر تعدّلها. هنا بتولّد البلوك وتلزقه هناك.")
        rows = [{"المستخدم": k, "مدير": bool(v.get("admin")), "البنوك": "، ".join(v.get("banks", [])) or "—",
                 "تحديث يدوي": bool(v.get("can_refresh", True)), "معطّل": bool(v.get("disabled"))} for k, v in sorted(U.items())]
        st.dataframe(rows, hide_index=True)
        st.subheader("إضافة مستخدم أو تعديل صلاحياته / كلمة مروره")
        user_block_form("admin", C["banks"])
    elif view == views[2]:
        st.header("🔌 حالة النظام والاتصال")
        o = secret("odoo", {}) or {}
        st.write({"عنوان Odoo": o.get("url", "—"), "قاعدة البيانات": o.get("db", "—"), "مستخدم Odoo": o.get("login", "—"),
                  "API key": "✅ موجود" if o.get("api_key") else "❌ ناقص", "موعد التحديث اليومي": C["refresh_time"],
                  "البنوك": C["banks"], "تقليل الأعمدة": C["prune"]})
        if str(o.get("url", "")).lower().startswith("http://"):
            st.warning("عنوان Odoo بيبدأ بـ http:// (من غير تشفير). الأفضل https://")
        if st.button("🧪 اختبار الاتصال بـ Odoo (من غير سحب بيانات)"):
            try:
                with st.spinner("جاري الفحص…"):
                    res = core.preflight(o, C["banks"])
                st.dataframe([{"البنك": r["bank"], "سليم": "✅" if r["ok"] else "❌", "عدد السجلات": r.get("records", "—"),
                               "عدد حقول القالب": r.get("fields", "—"), "ملاحظات": r["details"]} for r in res],
                             use_container_width=True, hide_index=True)
            except core.OdooError as e:
                st.error(str(e))
        st.subheader("البيانات المحفوظة حالياً في الذاكرة")
        with HUB.lock:
            cur = [(k, v) for k, v in HUB.data.items()]
        if cur:
            st.dataframe([{"البنك": k[0], "وضع": "تجربة %d" % k[1] if k[1] else "كامل", "الدورة": v["slot"],
                           "صفوف": v["result"]["rows"], "أعمدة": "%s/%s" % (v["result"]["columns"], v["result"]["all_columns"]),
                           "آخر تحديث": v["result"]["updated"], "ثواني": v["result"]["seconds"],
                           "تنبيهات": " | ".join(v["result"].get("warnings", [])) or "—"} for k, v in cur],
                         use_container_width=True, hide_index=True)
        else:
            st.caption("لا توجد بيانات محمّلة بعد.")
    else:
        st.header("📜 سجل النشاط")
        st.caption("آخر 1000 حدث منذ آخر تشغيل للتطبيق (الدخول، التحديثات، الأخطاء).")
        with HUB.lock:
            log = list(HUB.audit_log)[::-1]
        st.dataframe([{"الوقت": a, "المستخدم": b, "الحدث": c, "تفاصيل": d} for a, b, c, d in log],
                     use_container_width=True, hide_index=True)
    st.stop()

# ----------------------------------------------------------------- لوحة التحصيل
if not banks:
    st.warning("لا توجد بنوك مسموحة لحسابك. كلّم المدير.")
    st.stop()

odoo = secret("odoo", {}) or {}
with st.sidebar:
    bank = st.radio("البنك", banks, format_func=lambda b: BN.get(b, b))
    limit = int(st.number_input("🧪 وضع تجربة: عدد الصفوف (0 = كل البيانات)", min_value=0, value=0, step=1000)) if admin else 0

key = (bank, limit)
slot = core.refresh_slot(dt.datetime.now(C["tz"]), C["refresh_time"], C["tz"])
entry = HUB.entry(key)
fresh = bool(entry and entry["slot"] == slot)

with st.sidebar:
    can_refresh = bool(me.get("can_refresh", True)) or admin
    if can_refresh and st.button("🔄 تحديث الآن من Odoo"):
        if HUB.running(key):
            st.info("فيه تحديث شغال بالفعل.")
            st.session_state["waiting"] = key
        elif HUB.cooldown_left(key):
            st.warning("استنى %d ثانية قبل تحديث تاني." % HUB.cooldown_left(key))
        else:
            HUB.start(key, odoo, slot, me_name, prune=C["prune"], kind="manual")
            st.session_state["waiting"] = key
    st.caption("تحديث تلقائي يومياً بعد %s (توقيت الرياض)" % C["refresh_time"])

# تحديث تلقائي لو البيانات مش من دورة النهاردة
if not fresh and HUB.should_auto_start(key):
    HUB.start(key, odoo, slot, "auto:" + me_name, prune=C["prune"], kind="auto")

running = HUB.running(key)
if running and (not fresh or st.session_state.get("waiting") == key):
    wait_page(key, bank)             # بيعمل st.rerun() لما يخلص
if not running:
    st.session_state.pop("waiting", None)

job = HUB.job(key)
entry = HUB.entry(key)
if not entry:
    st.error("تعذّر سحب البيانات من Odoo: %s" % (job.get("error") or "سبب غير معروف"))
    st.caption("التطبيق هيحاول تاني تلقائياً بعد دقايق، أو اضغط تحديث. لو المشكلة مستمرة كلّم المدير.")
    st.stop()

res = entry["result"]
if not fresh:
    st.error("⚠️ فشل التحديث الأخير (%s). البيانات المعروضة قديمة — آخر تحديث ناجح: %s"
             % (job.get("error") or "غير معروف", res["updated"]))
if limit:
    st.warning("🧪 وضع تجربة: أول %s صف فقط — مش البيانات الكاملة." % format(res["rows"], ","))
for w in res.get("warnings", []):
    if admin:
        st.warning(w)

with st.sidebar:
    st.success("آخر تحديث: %s\n\n%s صف" % (res["updated"], format(res["rows"], ",")))

if st.session_state.get("viewed") != (bank, limit):
    st.session_state["viewed"] = (bank, limit)
    HUB.audit(me_name, "view", "%s limit=%s" % (bank, limit))

payload = {"bank": bank, "updated": res["updated"], "rows": res["rows"], "b64": res["b64"]}
inject = "<script>window.__ODOO__=%s;</script>" % json.dumps(payload).replace("</", "<\\/")
components.html(load_html().replace("<head>", "<head>" + inject, 1), height=C["height"], scrolling=False)
