# -*- coding: utf-8 -*-
"""اختبار مسارات app.py بدون Streamlit حقيقي (نسخة وهمية)، عشان نكشف أخطاء المنطق والأسماء."""
import datetime as dt
import os
import runpy
import sys
import time
import types
from unittest.mock import MagicMock

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
import core  # noqa: E402
RealHub = core.Hub
core.RETRY_DELAY = 0


class Stop(Exception):
    pass


class Rerun(Exception):
    pass


def make_st(secrets, session, form_ok=False, form_vals=None, cmd=None, calls=None):
    st = MagicMock(name="st")
    st.secrets = secrets
    st.session_state = session
    st.stop.side_effect = Stop
    st.rerun.side_effect = Rerun
    st.cache_resource = lambda f: f
    st.cache_data = lambda *a, **k: (lambda f: f) if not (a and callable(a[0])) else a[0]
    st.radio.side_effect = lambda label, options, index=0, key=None, **k: (session[key] if key and session.get(key) in options else (options[index] if not session.get("_pick") else session["_pick"].get(label, options[index])))
    st.number_input.return_value = 0
    st.button.side_effect = lambda label, *a, **k: False
    st.columns.side_effect = lambda spec, **k: [MagicMock() for _ in (range(spec) if isinstance(spec, int) else spec)]
    st.form_submit_button.return_value = form_ok
    vals = form_vals or {}
    st.text_input.side_effect = lambda label, **k: vals.get(label, "")
    st.multiselect.return_value = []
    st.tabs.side_effect = lambda labels: [MagicMock() for _ in labels]
    st.file_uploader.return_value = None
    st.text_area.side_effect = lambda label, **k: ''
    st.selectbox.side_effect = lambda label, options, index=0, **k: options[index]
    st.checkbox.return_value = False
    components = MagicMock()
    calls = calls if calls is not None else []

    def fake_component(**kw):
        calls.append(kw)
        return cmd

    components.declare_component.return_value = fake_component
    components.calls = calls

    class Mod(types.ModuleType):
        def __getattr__(self, n):
            if n == "components":
                return types.SimpleNamespace(v1=components)
            return getattr(st, n)
    return st, Mod("streamlit"), components


def run(secrets, session, **kw):
    st, mod, comp = make_st(secrets, session, **kw)
    sys.modules["streamlit"] = mod
    sys.modules["streamlit.components"] = mod.components
    sys.modules["streamlit.components.v1"] = comp
    sys.modules.pop("banking_page", None)          # بيربط st وقت الاستيراد، فنعيده مع كل تشغيل وهمي
    try:
        runpy.run_path(os.path.join(ROOT, "app.py"), run_name="__main__")
        out = "done"
    except Stop:
        out = "stop"
    except Rerun:
        out = "rerun"
    return out, st, comp


def dash(comp):
    return bool(comp.calls)


def payload(comp):
    return comp.calls[-1]["payload"]


def users():
    return {
        "boss": dict(core.hash_pw("BossPassword123"), banks=["*"], admin=True, can_refresh=True),
        "sup": dict(core.hash_pw("SupPassword1234"), banks=["SAB"], admin=False, can_refresh=False),
        "sup2": dict(core.hash_pw("SupPassword5678"), banks=["RIB", "SAB"], admin=False, can_refresh=True),
    }


ODOO = {"url": "http://127.0.0.1:1", "db": "d", "login": "l", "api_key": "KEY"}
SEC = lambda **extra: dict({"users": users(), "odoo": ODOO}, **extra)       # noqa: E731


def result(updated="2026-12-11 06:10"):
    return {"b64": "QUJD", "rows": 5, "records": 5, "columns": 3, "all_columns": 4, "updated": updated, "seconds": 1,
            "warnings": [], "limit": 0, "range": "", "template": "RIB"}


def now_slot():
    return core.refresh_slot(dt.datetime.now(core.TZ), "06:00", core.TZ)


def seeded_hub(banks=("RIB", "SAB"), kinds=("pf",)):
    hub = RealHub(pull_fn=lambda *a, **k: result())
    for b in banks:
        for k in kinds:
            hub.data[(b, 0, k)] = {"slot": now_slot(), "result": result()}
    core.Hub = lambda: hub
    return hub


def sess(user="boss", **extra):
    return dict({"user": user, "login_at": time.time()}, **extra)


def test_first_run():
    out, st, _ = run({"app": {}}, {})
    assert out == "stop" and any("الإعداد الأول" in str(c) for c in st.markdown.call_args_list)


def test_login_page_and_bad_password():
    seeded_hub()
    out, st, comp = run(SEC(), {})
    assert out == "stop" and not dash(comp)
    assert any("إجادة" in str(c) for c in comp.html.call_args_list)                  # شاشة الدخول المتحركة اتعرضت
    out, st, comp = run(SEC(), {}, form_ok=True, form_vals={"اسم المستخدم": "boss", "كلمة المرور": "wrong"})
    assert out == "stop" and st.error.called and not dash(comp)


def test_good_login_sets_session():
    seeded_hub()
    s = {}
    out, st, comp = run(SEC(), s, form_ok=True, form_vals={"اسم المستخدم": "BOSS", "كلمة المرور": "BossPassword123"})
    assert out == "rerun" and s["user"] == "boss"


def test_supervisor_payload_is_limited():
    seeded_hub()
    out, st, comp = run(SEC(), sess("sup"))
    p = payload(comp)
    assert out == "done" and p["banks"] == ["SAB"] and p["isAdmin"] is False and p["canRefresh"] is False
    assert "2082000" not in str(p)
    assert not any(c[0][0] == "القسم" for c in st.radio.call_args_list)           # مفيش أقسام إدارة


def test_admin_has_admin_sections():
    seeded_hub()
    s = sess("boss")
    out, st, comp = run(SEC(), s)
    p = payload(comp)
    assert out == "done" and p["isAdmin"] is True and p["banks"] == ["RIB", "SAB"]
    opts = [c for c in st.radio.call_args_list if c[0][0] == "القسم"][0][0][1]
    assert len(opts) == 6 and "🏦 Banking" in opts
    for v in (1, 2, 3, 4, 5):
        s["_pick"] = {"القسم": opts[v]}
        calls = []
        out, st2, comp2 = run(SEC(), s, calls=calls)
        assert out == "stop"
        assert bool(calls) == (opts[v] == "🏦 Banking")             # صفحة Banking بس هي اللي بتعرض مشهد 3D


def test_pull_command_starts_jobs_once():
    seen = []

    def pull(odoo, bank, **kw):
        seen.append((bank, kw.get("kind"), kw.get("template"), kw.get("date_from"), kw.get("date_to")))
        return result()
    hub = RealHub(pull_fn=pull)
    core.Hub = lambda: hub
    s = sess("boss")
    cmd = {"id": "1", "type": "pull", "bank": "RIB", "kinds": ["pf", "pay", "act"]}
    out, st, comp = run(SEC(), s, cmd=cmd)
    assert out == "rerun"                                       # اتبدأ سحب -> إعادة رسم
    time.sleep(0.5)
    n = len(seen)
    assert {k for _, k, *_ in seen} == {"pf", "pay", "act"}
    out, st, comp = run(SEC(), s, cmd=cmd)                      # نفس الأمر ما يتنفذش تاني
    assert len(seen) == n
    sets = payload(comp)["sets"]["RIB"]
    assert set(sets) == {"pf", "pay", "act"} and sets["pay"]["rows"] == 5 and "b64" in sets["pay"]


def test_payload_sends_data_once_then_on_demand():
    hub = seeded_hub(kinds=("pf",))
    s = sess("boss", sel={"RIB|pf": {"tpl": None, "from": None, "to": None}})
    out, st, comp = run(SEC(), s)
    assert "b64" in payload(comp)["sets"]["RIB"]["pf"]
    out, st, comp = run(SEC(), s)
    assert "b64" not in payload(comp)["sets"]["RIB"]["pf"]                 # ما اتبعتتش تاني
    out, st, comp = run(SEC(), s, cmd={"id": "n1", "type": "need", "bank": "RIB", "kind": "pf"})
    assert out == "rerun"
    out, st, comp = run(SEC(), s, cmd={"id": "n1", "type": "need", "bank": "RIB", "kind": "pf"})
    assert "b64" in payload(comp)["sets"]["RIB"]["pf"]                     # اتبعتت تاني بعد الطلب


def test_unauthorized_bank_is_ignored():
    seen = []
    hub = RealHub(pull_fn=lambda *a, **k: seen.append(a) or result())
    core.Hub = lambda: hub
    s = sess("sup")
    out, st, comp = run(SEC(), s, cmd={"id": "x", "type": "pull", "bank": "RIB", "kinds": ["pf"]})
    time.sleep(0.2)
    assert not seen and not s.get("sel")


def test_read_only_user_cannot_pick_template_or_force():
    seen = []

    def pull(odoo, bank, **kw):
        seen.append((kw.get("kind"), kw.get("template")))
        return result()
    hub = RealHub(pull_fn=pull)
    core.Hub = lambda: hub
    s = sess("sup")
    cmd = {"id": "a", "type": "pull", "bank": "SAB", "kinds": ["pay"], "force": True,
           "sel": {"pay": {"template": "Hacked", "from": "2026-01-01", "to": "2026-01-31"}}}
    run(SEC(), s, cmd=cmd)
    time.sleep(0.4)
    assert s["sel"]["SAB|pay"] == {"tpl": None, "from": None, "to": None}
    assert all(t != "Hacked" for _, t in seen)


def test_admin_template_and_range_selection():
    seen = []

    def pull(odoo, bank, **kw):
        seen.append((bank, kw.get("kind"), kw.get("template"), kw.get("date_from"), kw.get("date_to")))
        return result()
    hub = RealHub(pull_fn=pull)
    core.Hub = lambda: hub
    s = sess("boss")
    cmd = {"id": "b", "type": "pull", "bank": "RIB", "kinds": ["pay"], "force": True,
           "sel": {"pay": {"template": "payment RiB", "from": "2026-11-01", "to": "2026-11-15"}}}
    run(SEC(), s, cmd=cmd)
    time.sleep(0.4)
    assert ("RIB", "pay", "payment RiB", "2026-11-01", "2026-11-15") in seen
    assert ("RIB", 0, "pay", "2026-11-01..2026-11-15", "payment RiB") in hub.data
    # فترة غلط (بداية بعد نهاية) بتتشال
    cmd2 = {"id": "c", "type": "pull", "bank": "RIB", "kinds": ["act"], "force": True,
            "sel": {"act": {"template": None, "from": "2026-12-10", "to": "2026-12-01"}}}
    run(SEC(), s, cmd=cmd2)
    assert s["sel"]["RIB|act"]["from"] is None


def test_portfolio_ignores_date_range():
    hub = RealHub(pull_fn=lambda *a, **k: result())
    core.Hub = lambda: hub
    s = sess("boss")
    run(SEC(), s, cmd={"id": "d", "type": "pull", "bank": "RIB", "kinds": ["pf"], "force": True,
                       "sel": {"pf": {"from": "2026-01-01", "to": "2026-02-01"}}})
    assert s["sel"]["RIB|pf"]["from"] is None


def test_templates_command_admin_only():
    core.list_templates = lambda odoo, **k: {"pf": [{"name": "RIB", "fields": 9}], "pay": [{"name": "payment RiB", "fields": 7}], "act": []}
    seeded_hub()
    s = sess("boss")
    run(SEC(), s, cmd={"id": "t", "type": "templates"})
    out, st, comp = run(SEC(), s, cmd={"id": "t", "type": "templates"})
    assert payload(comp)["templates"]["pay"][0]["name"] == "payment RiB"
    s2 = sess("sup2")
    run(SEC(), s2, cmd={"id": "t", "type": "templates"})
    out, st, comp = run(SEC(), s2, cmd={"id": "t", "type": "templates"})
    assert payload(comp)["templates"] is None


def test_stale_data_is_flagged_and_refreshed():
    seen = []
    hub = RealHub(pull_fn=lambda *a, **k: (seen.append(1), time.sleep(0.2), result())[2])
    hub.data[("RIB", 0, "pf")] = {"slot": "2000-01-01 00:00", "result": result("old")}
    core.Hub = lambda: hub
    s = sess("boss", sel={"RIB|pf": {"tpl": None, "from": None, "to": None}})
    out, st, comp = run(SEC(app={"refresh_minutes": 15}), s)
    m = payload(comp)["sets"]["RIB"]["pf"]
    assert m["stale"] is True and m["updated"] == "old"               # القديم بيتعرض فوراً بتحذير
    time.sleep(0.5)
    assert seen                                                       # والتحديث اتبدأ في الخلفية


def test_theme_command_and_payload():
    import ui
    seeded_hub()
    s = sess("boss")
    run(SEC(), s, cmd={"id": "th1", "type": "theme", "name": "ocean"})
    assert s["theme"] == "ocean"
    out, st, comp = run(SEC(), s)
    p = payload(comp)
    assert p["theme"]["name"] == "ocean" and "html[data-theme]" in p["theme"]["css"]
    assert len(p["themes"]) == 11 and any(t["k"] == "clean" and t["light"] for t in p["themes"])
    run(SEC(), s, cmd={"id": "th2", "type": "theme", "name": "<script>"})            # اسم ثيم غلط بيتجاهل
    assert s["theme"] == "ocean"
    assert any("EJADA" in str(c) for c in st.markdown.call_args_list)                 # كارت الإعدادات في القايمة الجانبية
    assert len(ui.THEMES) == 11


def test_ack_is_returned_and_unknown_command_ignored():
    seeded_hub()
    s = sess("boss")
    run(SEC(), s, cmd={"id": "zz-1", "type": "whatever"})
    out, st, comp = run(SEC(), s)
    assert payload(comp)["ack"] == "zz-1"


def test_need_accepts_batched_items():
    seeded_hub()
    s = sess("boss", sel={"RIB|pf": {"tpl": None, "from": None, "to": None}, "SAB|pf": {"tpl": None, "from": None, "to": None}})
    run(SEC(), s)
    out, st, comp = run(SEC(), s)
    assert "b64" not in payload(comp)["sets"]["RIB"]["pf"]
    run(SEC(), s, cmd={"id": "n9", "type": "need", "items": [{"bank": "RIB", "kind": "pf"}, {"bank": "SAB", "kind": "pf"}]})
    out, st, comp = run(SEC(), s)
    assert "b64" in payload(comp)["sets"]["RIB"]["pf"] and "b64" in payload(comp)["sets"]["SAB"]["pf"]


def test_banking_page_renders_for_admin_only():
    seeded_hub()
    s = sess("boss", _pick={"القسم": "🏦 Banking"})
    out, st, comp = run(SEC(), s)
    assert out == "stop"
    p = payload(comp)
    assert p["height"] == 690 and p["selected"] == "maryam" and set(p) >= {"statuses", "badges", "selected"}
    # كليك على موظف داخل البنك 3D بيفتح مكتبه
    for emp in ("omar", "abqarino", "designer", "maryam"):
        s["_pick"] = {"القسم": "🏦 Banking"}
        out, st, comp = run(SEC(), s, cmd={"type": "select", "id": emp, "t": time.time()})
        assert out == "stop" and s["bank_sel"] == emp
        out, st, comp = run(SEC(), s)                                   # الرسم اللي بعده بيعكس الموظف المختار
        assert payload(comp)["selected"] == emp
    # المشرف العادي ما يشوفش القسم
    out, st, comp = run(SEC(), sess("sup"))
    assert not any(c[0][0] == "القسم" for c in st.radio.call_args_list)


def test_home_nav_to_banking_with_employee():
    seeded_hub()
    s = sess("boss")
    out, st, comp = run(SEC(), s, cmd={"type": "nav", "view": "bank", "emp": "omar", "id": "n1"})
    assert out == "rerun" and s["pending_nav"] == "🏦 Banking" and s["bank_sel"] == "omar"
    out, st, comp = run(SEC(), s)                                        # بعد إعادة الرسم: صفحة Banking مفتوحة والموظف المختار ظاهر
    assert s.get("nav_view") == "🏦 Banking" and "pending_nav" not in s
    assert out == "stop" and payload(comp)["selected"] == "omar" and payload(comp)["height"] == 690
    # المشرف العادي ما يقدرش يروح لـ Banking حتى لو بعت الأمر
    s2 = sess("sup2")
    run(SEC(), s2, cmd={"type": "nav", "view": "bank", "id": "n2"})
    assert "pending_nav" not in s2


def test_expired_and_disabled_sessions():
    seeded_hub()
    out, st, comp = run(SEC(), {"user": "boss", "login_at": 0})
    assert out == "stop" and not dash(comp)
    u = users()
    u["boss"]["disabled"] = True
    out, st, comp = run({"users": u, "odoo": ODOO}, sess("boss"))
    assert out == "stop" and not dash(comp)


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
