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

st.set_page_config(page_title="إجادة | لوحة التحصيل", page_icon="📊", layout="wide", initial_sidebar_state="collapsed")
HERE = os.path.dirname(os.path.abspath(__file__))
BN = {"RIB": "بنك الرياض (RIB)", "SAB": "بنك ساب (SAB)"}
TAB = {"pf": "pf", "pay": "pay", "act": "col"}          # نوع البيانات -> تبويب اللوحة
V_BANK = "🏦 Banking"
V_DASH, V_USERS, V_SYS, V_DIAG, V_LOG = "📊 لوحة التحصيل", "👥 إدارة المستخدمين", "🔌 حالة النظام والاتصال", "🔬 تشخيص البنوك", "📜 سجل النشاط"

REQUIRED_VERSION = 11
if getattr(core, "APP_VERSION", 0) < REQUIRED_VERSION or not hasattr(ui, "LOGIN_CSS"):
    st.error("⚠️ ملفات التطبيق على GitHub مش متحدّثة مع بعض: ملف core.py (أو ui.py) قديم. "
             "ارفع كل ملفات النسخة الجديدة (app.py و core.py و ui.py و dashboard.html و logo.png) ثم اعمل Reboot app.")
    st.stop()
def apply_theme(name):
    if ui.theme_ok(name):
        st.session_state["theme"] = name
        try:
            st.query_params["theme"] = name          # عشان الاختيار يفضل محفوظ في الرابط
        except Exception:                            # noqa: BLE001
            pass


def current_theme():
    t = st.session_state.get("theme")
    if not ui.theme_ok(t):
        try:
            q = st.query_params.get("theme")
        except Exception:                            # noqa: BLE001
            q = None
        t = q if ui.theme_ok(q) else "default"
        st.session_state["theme"] = t
    return t


THEME = current_theme()
st.markdown(ui.global_css(THEME), unsafe_allow_html=True)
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
        "prune": bool(a.get("prune", False)),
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


EJADA = components.declare_component("ejada_dashboard", path=os.path.join(HERE, "component"))
BANK3D = components.declare_component("ejada_bank3d", path=os.path.join(HERE, "component_bank"))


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
    st.markdown(ui.sidebar_header(LOGO, me_name, admin, banks, BN), unsafe_allow_html=True)
    st.markdown('<div class="sbx-h">القائمة</div>', unsafe_allow_html=True)
    views = [V_DASH] + ([V_BANK, V_USERS, V_SYS, V_DIAG, V_LOG] if admin else [])
    _pn = st.session_state.pop("pending_nav", None)          # تنقّل جاي من الواجهة الرئيسية (أيقونة Banking مثلاً)
    if _pn in views:
        st.session_state["nav_view"] = _pn
    view = st.radio("القسم", views, key="nav_view", label_visibility="collapsed") if len(views) > 1 else views[0]
    with st.expander("🎨 الألوان والثيمات"):
        _names = list(ui.THEMES)
        _pick = st.selectbox("الثيم", _names, index=_names.index(THEME),
                             format_func=lambda k: ui.THEMES[k]["emoji"] + " " + ui.THEMES[k]["label"], label_visibility="collapsed")
        st.markdown('<div class="sbx-sw"></div>', unsafe_allow_html=True)
        if _pick != THEME:
            apply_theme(_pick)
            st.rerun()
    if st.button("🚪 تسجيل الخروج"):
        HUB.audit(me_name, "logout")
        st.session_state.clear()
        st.rerun()

odoo = secret("odoo", {}) or {}

# ----------------------------------------------------------------- أقسام المدير
if admin and view != V_DASH:
    st.session_state["sent"] = {}
    if view == V_BANK:
        import banking_page
        banking_page.render(secret, BANK3D, logo=LOGO, tz_hours=float((secret("app", {}) or {}).get("tz_hours", 3)), home_view=V_DASH)
        st.stop()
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

limit = 0

can_refresh = bool(me.get("can_refresh", True)) or admin
KS = C["kinds"]
sel = st.session_state.setdefault("sel", {})        # "RIB|pay" -> {"tpl":..., "from":..., "to":...}
sent = st.session_state.setdefault("sent", {})      # "RIB|pay" -> آخر نسخة بيانات اتبعتت للوحة
_now = dt.datetime.now(C["tz"])
INTERVAL = C["refresh_minutes"]
slot = core.interval_slot(_now, INTERVAL, C["tz"]) if INTERVAL else core.refresh_slot(_now, C["refresh_time"], C["tz"])


def _d(v):
    try:
        return dt.date.fromisoformat(str(v)).isoformat() if v else None
    except ValueError:
        return None


def make_key(bank, kind, s):
    tp = (s.get("tpl") or "") if admin else ""
    rg = ""
    if kind != "pf" and (s.get("from") or s.get("to")):
        rg = "%s..%s" % (s.get("from") or "", s.get("to") or "")
    key = (bank, limit, kind)
    if tp:
        return key + (rg, tp)
    return key + (rg,) if rg else key


def start_sel(bank, kind, s, who, trigger):
    ranged = bool(kind != "pf" and (s.get("from") or s.get("to")))
    HUB.start(make_key(bank, kind, s), odoo, slot, who, prune=C["prune"], trigger=trigger, days=C["days"][kind],
              type_ids=C["type_ids"].get(bank), tz=C["odoo_tz"],
              template=((s.get("tpl") if admin else None) or C["templates"].get("%s_%s" % (kind, bank))),
              date_from=s.get("from") if ranged else None, date_to=s.get("to") if ranged else None)


def handle(cmd):
    """أوامر جاية من اللوحة (اختيار بنك / قالب / فترة / تحديث). بترجّع True لو حصل تغيير محتاج إعادة رسم."""
    t, changed = cmd.get("type"), False
    if t in ("pull", "refresh"):
        bank = str(cmd.get("bank") or "")
        targets = [bank] if bank else sorted({k.split("|")[0] for k in sel})
        for b in targets:
            if b not in banks:
                continue
            kinds = [k for k in (cmd.get("kinds") or KS) if k in KS]
            for k in kinds:
                idk = b + "|" + k
                s = dict(sel.get(idk) or {"tpl": None, "from": None, "to": None})
                new = (cmd.get("sel") or {}).get(k) if t == "pull" else None
                if isinstance(new, dict) and can_refresh:
                    tpl = new.get("template")
                    s["tpl"] = tpl[:120] if admin and isinstance(tpl, str) and tpl.strip() else None
                    s["from"], s["to"] = _d(new.get("from")), _d(new.get("to"))
                    if k == "pf" or (s["from"] and s["to"] and s["from"] > s["to"]):
                        s["from"] = s["to"] = None
                if sel.get(idk) != s:
                    sel[idk] = s
                    changed = True
                key = make_key(b, k, s)
                if HUB.running(key):
                    continue
                if bool(cmd.get("force")) or t == "refresh":
                    if can_refresh and not HUB.cooldown_left(key):
                        start_sel(b, k, s, me_name, "manual")
                        changed = True
                else:
                    e = HUB.entry(key)
                    if not (e and e["slot"] == slot) and HUB.should_auto_start(key):
                        start_sel(b, k, s, "auto:" + me_name, "auto")
                        changed = True
            if t == "pull":
                HUB.audit(me_name, "open", "%s %s" % (b, ",".join(kinds)))
    elif t == "templates" and admin:
        st.session_state["want_tpl"] = True
        if cmd.get("refresh"):
            st.session_state["tpl_nonce"] = st.session_state.get("tpl_nonce", 0) + 1
        changed = True
    elif t == "need":
        for it in (cmd.get("items") or [{"bank": cmd.get("bank"), "kind": cmd.get("kind")}]):
            sent.pop("%s|%s" % (it.get("bank"), it.get("kind")), None)
        changed = True
    elif t == "nav" and admin and cmd.get("view") == "bank":
        st.session_state["pending_nav"] = V_BANK
        if cmd.get("emp") in ("maryam", "abqarino", "omar", "designer"):
            st.session_state["bank_sel"] = cmd["emp"]
        changed = True
    elif t == "theme" and ui.theme_ok(cmd.get("name")):
        apply_theme(cmd["name"])
        changed = True
    return changed


# تحديث تلقائي للي اللوحة طلبته قبل كده ولسه مش من الدورة الحالية
for _idk, _s in list(sel.items()):
    _b, _k = _idk.split("|")
    if _b in banks and _k in KS:
        _key = make_key(_b, _k, _s)
        _e = HUB.entry(_key)
        if not (_e and _e["slot"] == slot) and HUB.should_auto_start(_key):
            start_sel(_b, _k, _s, "auto:" + me_name, "auto")


def build_payload():
    sets = {}
    for idk, s in sel.items():
        b, k = idk.split("|")
        if b not in banks or k not in KS:
            continue
        key = make_key(b, k, s)
        e, j = HUB.entry(key), HUB.job(key)
        d = {"state": "running" if HUB.running(key) else j.get("state", "idle"), "error": j.get("error", ""),
             "done": int(j.get("done") or 0), "total": int(j.get("total") or 0), "ar": core.KINDS[k]["ar"]}
        if e:
            r = e["result"]
            v = "%s#%s#%s" % (r["updated"], r["rows"], abs(hash(key)) % 10 ** 8)
            d.update(v=v, rows=r["rows"], updated=r["updated"], stale=e["slot"] != slot, warnings=r.get("warnings", []),
                     range=r.get("range", ""), template=r.get("template", ""))
            if sent.get(idk) != v:          # الداتا بتتبعت مرة واحدة بس لكل نسخة
                d["b64"] = r["b64"]
                sent[idk] = v
        sets.setdefault(b, {})[k] = d
    tpl = None
    if admin and st.session_state.get("want_tpl"):
        try:
            tpl = fetch_templates(odoo, st.session_state.get("tpl_nonce", 0))
        except core.OdooError as ex:
            tpl = {"error": str(ex)}
    return {"banks": banks, "names": BN, "isAdmin": admin, "canRefresh": can_refresh, "logo": LOGO, "height": C["height"],
            "sets": sets, "templates": tpl, "ack": st.session_state.get("last_cmd"),
            "theme": {"name": THEME, "css": ui.dash_theme_css(THEME)}, "themes": ui.themes_payload()}


val = EJADA(payload=build_payload(), key="dash", default=None)
if isinstance(val, dict) and val.get("id") and val.get("id") != st.session_state.get("last_cmd"):
    st.session_state["last_cmd"] = val["id"]
    handle(val)
    st.rerun()                      # دايماً بنعيد الرسم عشان اللوحة تستلم "ack" وتبعت الأمر اللي بعده

# طول ما فيه سحب شغال: نعيد الرسم كل ثانية ونصف عشان شريط التقدم يتحدّث
if any(HUB.running(make_key(_i.split("|")[0], _i.split("|")[1], _s)) for _i, _s in sel.items()
       if _i.split("|")[0] in banks and _i.split("|")[1] in KS):
    time.sleep(1.5)
    st.rerun()
