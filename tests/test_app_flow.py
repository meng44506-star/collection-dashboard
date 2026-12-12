# -*- coding: utf-8 -*-
"""اختبار مسارات app.py بدون Streamlit حقيقي (نسخة وهمية)، عشان نكشف أخطاء المنطق والأسماء."""
import datetime as dt
import os
import runpy
import sys
import types
from unittest.mock import MagicMock

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
import core  # noqa: E402
RealHub = core.Hub
core.RETRY_DELAY = 0


def dash(comp):
    """هل اتعرضت لوحة البيانات فعلاً (مش شاشة الدخول)؟"""
    return any('__ODOO__' in str(c[0][0]) for c in comp.html.call_args_list)


class Stop(Exception):
    pass


class Rerun(Exception):
    pass


def make_st(secrets, session, clicks=(), form_ok=False, form_vals=None, range_dates=None):
    st = MagicMock(name="st")
    st.secrets = secrets
    st.session_state = session
    st.stop.side_effect = Stop
    st.rerun.side_effect = Rerun
    st.cache_resource = lambda f: f
    st.cache_data = lambda *a, **k: (lambda f: f) if not (a and callable(a[0])) else a[0]
    st.radio.side_effect = lambda label, options, **k: options[0] if not session.get("_pick") else session["_pick"].get(label, options[0])
    st.number_input.return_value = 0
    st.button.side_effect = lambda label, *a, **k: label in clicks
    st.columns.side_effect = lambda spec, **k: [MagicMock() for _ in (range(spec) if isinstance(spec, int) else spec)]
    st.form_submit_button.return_value = form_ok
    vals = form_vals or {}
    st.text_input.side_effect = lambda label, **k: vals.get(label, "")
    st.multiselect.return_value = []
    st.checkbox.side_effect = lambda label, **k: bool(range_dates) and label.startswith("📅")
    st.date_input.side_effect = lambda label, **k: (range_dates or {}).get(label)
    components = MagicMock()

    class Mod(types.ModuleType):
        def __getattr__(self, n):
            if n == "components":
                return types.SimpleNamespace(v1=components)
            return getattr(st, n)
    mod = Mod("streamlit")
    return st, mod, components


def run(secrets, session, **kw):
    st, mod, comp = make_st(secrets, session, **kw)
    sys.modules["streamlit"] = mod
    sys.modules["streamlit.components"] = mod.components
    sys.modules["streamlit.components.v1"] = comp
    try:
        runpy.run_path(os.path.join(ROOT, "app.py"), run_name="__main__")
        out = "done"
    except Stop:
        out = "stop"
    except Rerun:
        out = "rerun"
    return out, st, comp


def users():
    return {
        "boss": dict(core.hash_pw("BossPassword123"), banks=["*"], admin=True, can_refresh=True),
        "sup": dict(core.hash_pw("SupPassword1234"), banks=["SAB"], admin=False, can_refresh=False),
    }


ODOO = {"url": "http://127.0.0.1:1", "db": "d", "login": "l", "api_key": "KEY"}


def seeded_hub(banks=("RIB", "SAB")):
    hub = RealHub()
    tz = core.TZ
    slot = core.refresh_slot(dt.datetime.now(tz), "06:00", tz)
    for b in banks:
        hub.data[(b, 0, "pf")] = {"slot": slot, "result": {"b64": "QUJD", "rows": 5, "records": 5, "columns": 3, "all_columns": 4,
                                                   "updated": "2026-12-11 06:10", "seconds": 1, "warnings": ["w"], "limit": 0}}
    core.Hub = lambda: hub
    return hub


def test_first_run():
    out, st, _ = run({"app": {}}, {})
    assert out == "stop" and any("الإعداد الأول" in str(c) for c in st.markdown.call_args_list)


def test_login_page_and_bad_password():
    seeded_hub()
    out, st, comp = run({"users": users(), "odoo": ODOO}, {})
    assert out == "stop" and not dash(comp)
    st2_vals = {"اسم المستخدم": "boss", "كلمة المرور": "wrong"}
    out, st, comp = run({"users": users(), "odoo": ODOO}, {}, form_ok=True, form_vals=st2_vals)
    assert out == "stop" and st.error.called and not dash(comp)


def test_good_login_sets_session():
    seeded_hub()
    sess = {}
    out, st, comp = run({"users": users(), "odoo": ODOO}, sess, form_ok=True,
                        form_vals={"اسم المستخدم": "BOSS", "كلمة المرور": "BossPassword123"})
    assert out == "rerun" and sess["user"] == "boss"


def test_supervisor_sees_only_allowed_bank():
    hub = seeded_hub()
    sess = {"user": "sup", "login_at": 1e12}
    import time
    sess["login_at"] = time.time()
    out, st, comp = run({"users": users(), "odoo": ODOO}, sess)
    assert out == "done" and dash(comp)
    html = [c[0][0] for c in comp.html.call_args_list if "__ODOO__" in str(c[0][0])][-1]
    assert '"bank": "SAB"' in html and "2082000" not in html
    banks_offered = [c for c in st.radio.call_args_list if c[0][0] == "البنك"][0][0][1]
    assert banks_offered == ["SAB"]
    assert not any(c[0][0].startswith("🔄") for c in st.button.call_args_list)       # مفيش زر تحديث للمشرف ده


def test_admin_gets_refresh_and_admin_views():
    seeded_hub()
    import time
    sess = {"user": "boss", "login_at": time.time()}
    out, st, comp = run({"users": users(), "odoo": ODOO}, sess)
    assert out == "done"
    assert any(c[0][0].startswith("🔄") for c in st.button.call_args_list)
    assert len([c for c in st.radio.call_args_list if c[0][0] == "القسم"][0][0][1]) == 5
    for v in (1, 2, 3, 4):
        sess["_pick"] = {"القسم": [c for c in st.radio.call_args_list if c[0][0] == "القسم"][0][0][1][v]}
        out, st, comp = run({"users": users(), "odoo": ODOO}, sess)
        assert out == "stop" and not dash(comp)


def test_supervisor_cannot_open_admin_views():
    seeded_hub()
    import time
    sess = {"user": "sup", "login_at": time.time(), "_pick": {"القسم": "👥 إدارة المستخدمين"}}
    out, st, comp = run({"users": users(), "odoo": ODOO}, sess)
    assert out == "done"            # القسم مش موجود أصلاً للمشرف، فبيفتح اللوحة العادية
    assert not any(c[0][0] == "القسم" for c in st.radio.call_args_list)


def test_interval_mode_shows_stale_data_while_refreshing():
    import time
    hub = RealHub(pull_fn=lambda *a, **k: time.sleep(1.5) or {"rows": 1, "seconds": 0, "updated": "x", "columns": 1,
                                                          "all_columns": 1, "b64": "QQ==", "warnings": []})
    hub.data[("RIB", 0, "pf")] = {"slot": "2000-01-01 00:00", "result": {"b64": "QUJD", "rows": 5, "records": 5, "columns": 3, "all_columns": 4,
                                                                 "updated": "old", "seconds": 1, "warnings": [], "limit": 0}}
    core.Hub = lambda: hub
    sess = {"user": "boss", "login_at": time.time()}
    out, st, comp = run({"users": users(), "odoo": ODOO, "app": {"refresh_minutes": 15}}, sess)
    assert out == "done" and dash(comp)                       # بيعرض القديم فوراً
    assert hub.running(("RIB", 0, "pf"))                                  # والتحديث شغال في الخلفية
    # لو النظام يومي (من غير refresh_minutes) والبيانات قديمة -> صفحة انتظار مش بيانات
    hub2 = RealHub(pull_fn=lambda *a, **k: time.sleep(1.5) or {})
    hub2.data[("RIB", 0, "pf")] = hub.data[("RIB", 0, "pf")]
    core.Hub = lambda: hub2
    out, st, comp = run({"users": users(), "odoo": ODOO}, {"user": "boss", "login_at": time.time()})
    assert not dash(comp)


def test_date_range_creates_separate_keys_and_waits():
    import time
    seen = []

    def pull(odoo, bank, **kw):
        seen.append((kw.get("kind"), kw.get("date_from"), kw.get("date_to")))
        time.sleep(0.4)
        return {"rows": 1, "seconds": 0, "updated": "x", "columns": 1, "all_columns": 1, "b64": "QQ==", "warnings": [], "range": "r"}
    hub = RealHub(pull_fn=pull)
    core.Hub = lambda: hub
    seeded = seeded_hub.__wrapped__ if hasattr(seeded_hub, "__wrapped__") else None
    slot = core.refresh_slot(dt.datetime.now(core.TZ), "06:00", core.TZ)
    hub.data[("RIB", 0, "pf")] = {"slot": slot, "result": {"b64": "QUJD", "rows": 5, "records": 5, "columns": 3, "all_columns": 4,
                                                         "updated": "t", "seconds": 1, "warnings": [], "limit": 0}}
    sess = {"user": "boss", "login_at": time.time()}
    d1, d2 = dt.date(2026, 11, 1), dt.date(2026, 11, 15)
    out, st, comp = run({"users": users(), "odoo": ODOO}, sess, range_dates={"من تاريخ": d1, "إلى تاريخ": d2})
    time.sleep(0.8)
    rng_keys = [k for k in list(hub.data) + list(hub.jobs) if len(k) > 3]
    assert rng_keys and all(k[3] == "2026-11-01..2026-11-15" for k in rng_keys)
    assert ("pay", "2026-11-01", "2026-11-15") in seen and ("act", "2026-11-01", "2026-11-15") in seen
    assert not any(s[0] == "pf" and s[1] for s in seen)                   # المحفظة مش بتتأثر بالفترة


def test_expired_and_disabled_sessions():
    seeded_hub()
    out, st, comp = run({"users": users(), "odoo": ODOO}, {"user": "boss", "login_at": 0})
    assert out == "stop" and not dash(comp)
    u = users()
    u["boss"]["disabled"] = True
    import time
    out, st, comp = run({"users": u, "odoo": ODOO}, {"user": "boss", "login_at": time.time()})
    assert out == "stop" and not dash(comp)


def test_no_data_and_failed_job_shows_error():
    hub = RealHub(pull_fn=lambda *a, **k: (_ for _ in ()).throw(core.OdooError("فشل")))
    core.Hub = lambda: hub
    import time
    sess = {"user": "boss", "login_at": time.time()}
    # أول تشغيل: بيبدأ سحب في الخلفية ويفضل في صفحة الانتظار لحد ما يخلص، بعدها rerun
    out, st, comp = run({"users": users(), "odoo": ODOO}, sess)
    assert out in ("rerun", "stop")          # الفشل ممكن يحصل قبل أو بعد صفحة الانتظار
    time.sleep(0.3)
    out, st, comp = run({"users": users(), "odoo": ODOO}, sess)
    assert out == "stop" and st.error.called and not dash(comp)
    assert "فشل" in str(st.error.call_args_list)


if __name__ == "__main__":
    fails = 0
    for n, f in sorted(globals().items()):
        if n.startswith("test_"):
            try:
                f()
                print("ok  ", n)
            except Exception as e:           # noqa: BLE001
                import traceback
                fails += 1
                print("FAIL", n, repr(e))
                traceback.print_exc()
    sys.exit(1 if fails else 0)
