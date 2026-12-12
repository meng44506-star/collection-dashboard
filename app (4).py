# -*- coding: utf-8 -*-
"""
لوحة التحصيل — شركة إجادة (Streamlit + Odoo)
- تسجيل دخول لكل مستخدم + صلاحيات لكل بنك (بيعدّلها المدير فقط من Streamlit Secrets).
- مفتاح Odoo API محفوظ في Secrets فقط (مش في GitHub ولا في المتصفح).
- بيسحب المحفظة + السدادات + النشاط، وبيحدّث تلقائياً كل N دقيقة أو مرة يومياً، وزر تحديث يدوي حسب الصلاحية.
"""
import json
import os
import time
import datetime as dt
from collections.abc import Mapping

import streamlit as st
import streamlit.components.v1 as components

import core
import ui

st.set_page_config(page_title="إجادة | لوحة التحصيل", page_icon="📊", layout="wide", initial_sidebar_state="expanded")
HERE = os.path.dirname(os.path.abspath(__file__))
BN = {"RIB": "بنك الرياض (RIB)", "SAB": "بنك ساب (SAB)"}
TAB = {"pf": "pf", "pay": "pay", "act": "col"}          # نوع البيانات -> تبويب اللوحة
V_DASH, V_USERS, V_SYS, V_DIAG, V_LOG = "📊 لوحة التحصيل", "👥 إدارة المستخدمين", "🔌 حالة النظام والاتصال", "🔬 تشخيص البنوك", "📜 سجل النشاط"

REQUIRED_VERSION = 7
if getattr(core, "APP_VERSION", 0) < REQUIRED_VERSION or not hasattr(ui, "LOGIN_CSS"):
    st.error("⚠️ ملفات التطبيق على GitHub مش متحدّثة مع بعض: ملف core.py (أو ui.py) قديم. "
             "ارفع كل ملفات النسخة الجديدة (app.py و core.py و ui.py و dashboard.html و logo.png) ثم اعمل Reboot app.")
    st.stop()
st.markdown(ui.GLOBAL_CSS, unsafe_allow_html=True)
LOGO = ui.logo_b64()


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


def _int(v, d):
    try:
        return max(0, int(v))
    except (TypeError, ValueError):
        return d


def app_cfg():
    a = secret("app", {}) or {}
    rt = str(a.get("refresh_time", "06:00"))
    days = dict(core.DEFAULT_DAYS)
    days["pay"] = _int(a.get("pay_days"), days["pay"])
    days["act"] = _int(a.get("act_days"), days["act"])
    kinds = [k for k in (a.get("kinds") or ["pf", "pay", "act"]) if k in core.KINDS]
    if "pf" not in kinds:
        kinds.insert(0, "pf")
    tids = {}
    for b, v in (secret("type_ids", {}) or {}).items():
        if isinstance(v, list) and v:
            tids[str(b)] = [int(x) for x in v]
    tpl = {str(k): str(v) for k, v in (secret("templates", {}) or {}).items() if isinstance(v, str) and v.strip()}
    return {
        "templates": tpl,
        "refresh_time": rt if core.valid_hhmm(rt) else "06:00",
        "refresh_minutes": _int(a.get("refresh_minutes"), 0),          # 0 = مرة يومياً، غير كده = كل N دقيقة
        "banks": [str(b) for b in a.get("banks", ["RIB", "SAB"])],
        "prune": bool(a.get("prune", True)),
        "height": _int(a.get("height"), 1000) or 1000,
        "session_hours": float(a.get("session_hours", 12)),
        "tz": core.get_tz(a.get("tz_hours", 3)),
        "odoo_tz": str(a.get("odoo_tz", core.DEFAULT_TZ)),
        "kinds": kinds, "days": days, "type_ids": tids,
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


@st.cache_data(ttl=300, show_spinner=False)
def fetch_templates(_odoo, nonce):
    return core.list_templates(_odoo)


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
    kind = key[2] if len(key) > 2 else "pf"
    st.markdown("### ⏳ جاري سحب %s — %s من Odoo" % (core.KINDS[kind]["ar"], BN.get(bank, bank)))
    st.caption("ممكن ياخد دقايق حسب حجم البيانات. ممكن تسيب الصفحة مفتوحة وهتتحمّل لوحدها.")
    bar, txt = st.progress(0.0), st.empty()
    while HUB.running(key):
        j = HUB.job(key)
        done, total = int(j.get("done") or 0), int(j.get("total") or 0)
        bar.progress(min(1.0, done / total) if total else 0.0)
        txt.caption("تم سحب %s من %s" % (format(done, ","), format(total, ",") if total else "…"))
        time.sleep(1.5)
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
    st.markdown(ui.LOGIN_CSS, unsafe_allow_html=True)
    st.markdown(ui.FX_HTML, unsafe_allow_html=True)
    brand_col, form_col = st.columns([1.3, 1], gap="large")
    with brand_col:
        components.html(ui.brand_panel(LOGO), height=780)
    with form_col:
        st.markdown(ui.FORM_HEAD, unsafe_allow_html=True)
        with st.form("login"):
            u_in = st.text_input("اسم المستخدم")
            p_in = st.text_input("كلمة المرور", type="password")
            ok = st.form_submit_button("دخول  ←")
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
        st.markdown(ui.FORM_FOOT, unsafe_allow_html=True)
    st.stop()

admin = bool(me.get("admin"))
banks = core.user_banks(me, C["banks"])

# ----------------------------------------------------------------- الشريط الجانبي
with st.sidebar:
    st.markdown(ui.sidebar_brand(LOGO), unsafe_allow_html=True)
    st.markdown("**👤 %s%s**" % (me_name, " (مدير)" if admin else ""))
    if st.button("خروج"):
        HUB.audit(me_name, "logout")
        st.session_state.clear()
        st.rerun()
    st.divider()
    views = [V_DASH] + ([V_USERS, V_SYS, V_DIAG, V_LOG] if admin else [])
    view = st.radio("القسم", views) if len(views) > 1 else views[0]

odoo = secret("odoo", {}) or {}

# ----------------------------------------------------------------- أقسام المدير
if admin and view != V_DASH:
    if view == V_USERS:
        st.header("👥 إدارة المستخدمين")
        st.caption("الصلاحيات محفوظة في Streamlit Secrets وانت بس اللي تقدر تعدّلها. هنا بتولّد البلوك وتلزقه هناك.")
        rows = [{"المستخدم": k, "مدير": bool(v.get("admin")), "البنوك": "، ".join(v.get("banks", [])) or "—",
                 "تحديث يدوي": bool(v.get("can_refresh", True)), "معطّل": bool(v.get("disabled"))} for k, v in sorted(U.items())]
        st.dataframe(rows, hide_index=True)
        st.subheader("إضافة مستخدم أو تعديل صلاحياته / كلمة مروره")
        user_block_form("admin", C["banks"])
    elif view == V_SYS:
        st.header("🔌 حالة النظام والاتصال")
        st.write({"عنوان Odoo": odoo.get("url", "—"), "قاعدة البيانات": odoo.get("db", "—"), "مستخدم Odoo": odoo.get("login", "—"),
                  "API key": "✅ موجود" if odoo.get("api_key") else "❌ ناقص",
                  "التحديث": ("كل %d دقيقة" % C["refresh_minutes"]) if C["refresh_minutes"] else "يومياً بعد " + C["refresh_time"],
                  "البنوك": C["banks"], "أنواع البيانات": C["kinds"], "فترة السدادات/النشاط (يوم)": {k: C["days"][k] for k in ("pay", "act")},
                  "توقيت Odoo": C["odoo_tz"], "ربط يدوي لأنواع المحافظ": C["type_ids"] or "تلقائي بالاسم", "تقليل الأعمدة": C["prune"]})
        if str(odoo.get("url", "")).lower().startswith("http://"):
            st.warning("عنوان Odoo بيبدأ بـ http:// (من غير تشفير). الأفضل https://")
        if st.button("🧪 اختبار الاتصال بـ Odoo (من غير سحب بيانات)"):
            try:
                with st.spinner("جاري الفحص…"):
                    res = core.preflight(odoo, C["banks"])
                st.dataframe([{"البنك": r["bank"], "سليم": "✅" if r["ok"] else "❌", "عدد السجلات": r.get("records", "—"),
                               "عدد حقول القالب": r.get("fields", "—"), "ملاحظات": r["details"]} for r in res], hide_index=True)
            except core.OdooError as e:
                st.error(str(e))
        st.subheader("البيانات المحفوظة حالياً في الذاكرة")
        with HUB.lock:
            cur = list(HUB.data.items())
        if cur:
            st.dataframe([{"النوع": core.KINDS[(k[2] if len(k) > 2 else "pf")]["ar"], "البنك": k[0],
                           "وضع": "تجربة %d" % k[1] if k[1] else "كامل", "الدورة": v["slot"], "صفوف": v["result"]["rows"],
                           "أعمدة": "%s/%s" % (v["result"]["columns"], v["result"]["all_columns"]),
                           "آخر تحديث": v["result"]["updated"], "ثواني": v["result"]["seconds"],
                           "تنبيهات": " | ".join(v["result"].get("warnings", [])) or "—"} for k, v in cur], hide_index=True)
        else:
            st.caption("لا توجد بيانات محمّلة بعد.")
    elif view == V_DIAG:
        st.header("🔬 تشخيص ربط البنوك")
        st.caption("بيعرض كل أنواع المحافظ (Portfolio Types) في Odoo وعدد سجلات كل واحد، وإزاي كل بنك بيتربط بيها، "
                   "وهل قوالب التصدير موجودة للمحفظة والسدادات والنشاط. استخدمه لو أرقام بنك طلعت غلط.")
        if st.button("▶️ تشغيل التشخيص"):
            try:
                with st.spinner("جاري الفحص… (بيقرا من Odoo من غير سحب بيانات)"):
                    st.session_state["diag"] = core.diagnose(odoo, C["banks"], C["type_ids"], templates_cfg=C["templates"])
            except core.OdooError as e:
                st.error(str(e))
        d = st.session_state.get("diag")
        if d:
            st.subheader("أنواع المحافظ الموجودة في Odoo")
            st.dataframe([{"ID": t["id"], "الاسم": t["name"], "عدد السجلات": t["records"]} for t in d["types"]], hide_index=True)
            st.subheader("ربط كل بنك")
            st.dataframe([{"البنك": b["bank"], "طريقة الربط": b["source"], "IDs المستخدمة": ", ".join(map(str, b["ids"])) or "❌ لا يوجد",
                           "الأنواع المطابقة": " | ".join(b["names"]) or "—", "عدد سجلات المحفظة": b["records"],
                           "قالب المحفظة": b["pf"], "قالب السدادات": b["pay"], "قالب النشاط": b["act"]} for b in d["banks"]], hide_index=True)
            st.subheader("قوالب التصدير الموجودة في Odoo لكل نوع بيانات")
            for t in d.get("templates", []):
                st.markdown("**%s** (`%s`): %s" % (t["ar"], t["model"], " ، ".join("%s (%d حقل)" % (x["name"], x["fields"]) for x in t["templates"]) or "❌ لا توجد قوالب"))
            st.info("لو اسم قالب مختلف عن اسم البنك: حدده في Secrets تحت [templates] مثلاً  pay_RIB = \"اسم القالب\"  أو  act_SAB = \"اسم القالب\" .\n\n"
                    "لو بنك بيسحب بيانات بنك تاني: شوف الجدول الأول، وحدد الـ ID الصحيح لنوع المحفظة، وحطه في Secrets تحت "
                    "[type_ids] مثلاً:  SAB = [7]")
    else:
        st.header("📜 سجل النشاط")
        st.caption("آخر 1000 حدث منذ آخر تشغيل للتطبيق (الدخول، التحديثات، الأخطاء).")
        with HUB.lock:
            log = list(HUB.audit_log)[::-1]
        st.dataframe([{"الوقت": a, "المستخدم": b, "الحدث": c, "تفاصيل": d} for a, b, c, d in log], hide_index=True)
    st.stop()

# ----------------------------------------------------------------- لوحة التحصيل
if not banks:
    st.warning("لا توجد بنوك مسموحة لحسابك. كلّم المدير.")
    st.stop()

with st.sidebar:
    bank = st.radio("البنك", banks, format_func=lambda b: BN.get(b, b))
    limit = int(st.number_input("🧪 وضع تجربة: عدد الصفوف (0 = كل البيانات)", min_value=0, value=0, step=1000)) if admin else 0
    st.divider()
    rng_from = rng_to = None
    if st.checkbox("📅 فلترة السدادات والنشاط بفترة محددة", value=False):
        _today = dt.datetime.now(C["tz"]).date()
        _f = st.date_input("من تاريخ", value=_today - dt.timedelta(days=30))
        _t = st.date_input("إلى تاريخ", value=_today)
        if _f > _t:
            st.error("تاريخ البداية بعد تاريخ النهاية.")
        else:
            rng_from, rng_to = _f, _t
            st.caption("السدادات حسب Date of Receipt، والنشاط حسب Created on. المحفظة مش بتتأثر بالفترة.")
            if (_t - _f).days > 92:
                st.warning("فترة طويلة (أكتر من 3 شهور) — سحب النشاط ممكن ياخد وقت كبير.")
    TPL_SEL = {}
    if admin:
        with st.expander("🧩 اختيار قالب التصدير"):
            st.caption("اختار القالب اللي هيتسحب بيه كل نوع بيانات. لو سبته على «الافتراضي» بيستخدم اسم القالب من Secrets أو اسم البنك.")
            try:
                avail = fetch_templates(odoo, st.session_state.get("tpl_nonce", 0))
            except core.OdooError as e:
                avail = None
                st.error(str(e))
            if st.button("🔄 تحديث قائمة القوالب"):
                st.session_state["tpl_nonce"] = st.session_state.get("tpl_nonce", 0) + 1
                st.rerun()
            for _k in C["kinds"]:
                if not avail:
                    break
                _opts = {"— الافتراضي —": None}
                for _t in avail.get(_k, []):
                    _opts["%s (%d حقل)" % (_t["name"], _t["fields"])] = _t["name"]
                _label = st.selectbox("%s قالب %s" % ("🏦" if _k == "pf" else "💰" if _k == "pay" else "📞", core.KINDS[_k]["ar"]),
                                      list(_opts), key="tpl_%s_%s" % (bank, _k))
                if _opts.get(_label):
                    TPL_SEL[_k] = _opts[_label]
RNG = "%s..%s" % (rng_from.isoformat(), rng_to.isoformat()) if rng_from and rng_to else ""

KS = C["kinds"]
def make_key(k):
    rg = RNG if k != "pf" else ""
    tp = TPL_SEL.get(k) or ""
    key = (bank, limit, k)
    if tp:
        return key + (rg, tp)
    return key + (rg,) if rg else key


keys = {k: make_key(k) for k in KS}
pkey = keys["pf"]
_now = dt.datetime.now(C["tz"])
INTERVAL = C["refresh_minutes"]
slot = core.interval_slot(_now, INTERVAL, C["tz"]) if INTERVAL else core.refresh_slot(_now, C["refresh_time"], C["tz"])


def start_kind(k, who, trigger):
    ranged = bool(RNG and k != "pf")
    HUB.start(keys[k], odoo, slot, who, prune=C["prune"], trigger=trigger, days=C["days"][k],
              type_ids=C["type_ids"].get(bank), tz=C["odoo_tz"],
              template=TPL_SEL.get(k) or C["templates"].get("%s_%s" % (k, bank)),
              date_from=rng_from.isoformat() if ranged else None, date_to=rng_to.isoformat() if ranged else None)


can_refresh = bool(me.get("can_refresh", True)) or admin
with st.sidebar:
    if can_refresh and st.button("🔄 تحديث الآن من Odoo"):
        if HUB.running(pkey):
            st.info("فيه تحديث شغال بالفعل.")
            st.session_state["waiting"] = [pkey]
        elif HUB.cooldown_left(pkey):
            st.warning("استنى %d ثانية قبل تحديث تاني." % HUB.cooldown_left(pkey))
        else:
            for k in KS:
                if not HUB.running(keys[k]):
                    start_kind(k, me_name, "manual")
            st.session_state["waiting"] = [pkey]
    st.button("🔃 عرض آخر بيانات جاهزة")           # أي ضغطة = إعادة تحميل اللوحة بآخر ما اتسحب
    st.caption("تحديث تلقائي كل %d دقيقة" % INTERVAL if INTERVAL else "تحديث تلقائي يومياً بعد %s (توقيت الرياض)" % C["refresh_time"])

entry = HUB.entry(pkey)
fresh = bool(entry and entry["slot"] == slot)

# لو المستخدم غيّر الفترة: نستنى سحب السدادات/النشاط للفترة الجديدة بدل ما نعرض لوحة فاضية
_sig = (RNG, tuple(sorted(TPL_SEL.items())))
if st.session_state.get("sel_seen") != _sig:
    st.session_state["sel_seen"] = _sig
    _custom = [keys[k] for k in KS if len(keys[k]) > 3]
    if _custom:
        st.session_state["waiting"] = _custom

# تحديث تلقائي لأي نوع بيانات مش من الدورة الحالية
for k in KS:
    e = HUB.entry(keys[k])
    if not (e and e["slot"] == slot) and HUB.should_auto_start(keys[k]):
        start_kind(k, "auto:" + me_name, "auto")

running = HUB.running(pkey)
# مع التحديث كل N دقيقة: لو فيه بيانات (أقدم بدقايق) نعرضها ونحدّث في الخلفية بدل ما نخلّي المستخدم يستنى
stale_ok = bool(INTERVAL and entry)
waiting = [k for k in (st.session_state.get("waiting") or []) if HUB.running(k)]
if waiting:
    wait_page(waiting[0], bank)       # بيعمل st.rerun() لما يخلص
elif running and not fresh and not stale_ok:
    wait_page(pkey, bank)
if not waiting:
    st.session_state.pop("waiting", None)

job = HUB.job(pkey)
entry = HUB.entry(pkey)
if not entry:
    st.error("تعذّر سحب بيانات المحفظة من Odoo: %s" % (job.get("error") or "سبب غير معروف"))
    st.caption("التطبيق هيحاول تاني تلقائياً بعد دقايق، أو اضغط تحديث. لو المشكلة مستمرة كلّم المدير.")
    st.stop()

res = entry["result"]
if not fresh and running:
    st.info("🔄 جاري تحديث البيانات في الخلفية. المعروض حالياً آخر تحديث: %s." % res["updated"])
elif not fresh:
    st.error("⚠️ فشل التحديث الأخير (%s). البيانات المعروضة قديمة — آخر تحديث ناجح: %s"
             % (job.get("error") or "غير معروف", res["updated"]))
if limit:
    st.warning("🧪 وضع تجربة: أول %s صف فقط من كل نوع — مش البيانات الكاملة." % format(limit, ","))


def build_sets():
    sets = {}
    for k in KS:
        key = keys[k]
        e, j = HUB.entry(key), HUB.job(key)
        d = {"state": "running" if HUB.running(key) else j.get("state", "idle"), "error": j.get("error", ""),
             "done": int(j.get("done") or 0), "total": int(j.get("total") or 0), "ar": core.KINDS[k]["ar"]}
        if e:
            r = e["result"]
            d.update(b64=r["b64"], rows=r["rows"], updated=r["updated"], stale=e["slot"] != slot,
                     warnings=r.get("warnings", []), days=r.get("days", 0), range=r.get("range", ""),
                     template=r.get("template", ""))
        sets[TAB[k]] = d
    return sets


sets = build_sets()
with st.sidebar:
    st.markdown("**حالة البيانات**")
    for k in KS:
        s = sets[TAB[k]]
        if s.get("rows") is not None:
            icon = "⚠️" if s.get("stale") else "✅"
            line = "%s %s: %s صف · %s%s%s" % (icon, s["ar"], format(s["rows"], ","), s["updated"],
                                              (" · 📅 " + s["range"]) if s.get("range") else "",
                                              (" · 🧩 " + s["template"]) if s.get("template") else "")
        elif s["state"] == "running":
            line = "⏳ %s: جاري السحب…" % s["ar"]
        else:
            line = "❌ %s: %s" % (s["ar"], s.get("error") or "لم تُسحب بعد")
        st.caption(line)
        if admin:
            for w in s.get("warnings", []):
                st.warning(w)
            if s["state"] == "error" and s.get("rows") is not None:
                st.warning("%s: فشل التحديث الأخير — %s" % (s["ar"], s["error"]))

if st.session_state.get("viewed") != (bank, limit):
    st.session_state["viewed"] = (bank, limit)
    HUB.audit(me_name, "view", "%s limit=%s" % (bank, limit))

payload = {"bank": bank, "bankName": BN.get(bank, bank), "canRefresh": can_refresh, "logo": LOGO, "sets": sets}
inject = "<script>window.__ODOO__=%s;</script>" % json.dumps(payload).replace("</", "<\\/")
components.html(load_html().replace("<head>", "<head>" + inject, 1), height=C["height"], scrolling=False)
