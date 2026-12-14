# -*- coding: utf-8 -*-
import base64
import datetime as dt
import gzip
import json
import os
import socket
import sys
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import core                      # noqa: E402
import mock_odoo as mo           # noqa: E402

core.RETRY_DELAY = 0


def decode(res):
    d = json.loads(gzip.decompress(base64.b64decode(res["b64"])).decode("utf-8"))
    return d["columns"], d["rows"]


def cfg(url, key=mo.API_KEY):
    return {"url": url, "db": mo.DB, "login": mo.LOGIN, "api_key": key}


class Auth(unittest.TestCase):
    def setUp(self):
        r = core.hash_pw("CorrectHorse123")
        self.u = {"mohamed": dict(r, banks=["*"], admin=True), "sup1": dict(core.hash_pw("SupervisorPw99"), banks=["RIB"]),
                  "off": dict(core.hash_pw("DisabledPw1234"), banks=["RIB"], disabled=True)}

    def test_ok_and_wrong(self):
        self.assertTrue(core.verify_user(self.u, "mohamed", "CorrectHorse123"))
        self.assertTrue(core.verify_user(self.u, "  MOHAMED ", "CorrectHorse123"))   # الاسم مش حساس لحالة الحروف
        self.assertFalse(core.verify_user(self.u, "mohamed", "correcthorse123"))
        self.assertFalse(core.verify_user(self.u, "mohamed", ""))
        self.assertFalse(core.verify_user(self.u, "nobody", "x"))
        self.assertFalse(core.verify_user(self.u, "off", "DisabledPw1234"))            # معطّل

    def test_banks(self):
        self.assertEqual(core.user_banks(self.u["mohamed"], ["RIB", "SAB"]), ["RIB", "SAB"])
        self.assertEqual(core.user_banks(self.u["sup1"], ["RIB", "SAB"]), ["RIB"])
        self.assertEqual(core.user_banks({"banks": []}, ["RIB", "SAB"]), [])
        self.assertEqual(core.user_banks({"banks": ["XYZ"]}, ["RIB", "SAB"]), [])

    def test_block(self):
        b = core.build_user_block("Sup2", "LongPassword12", ["SAB"], can_refresh=False)
        self.assertIn("[users.sup2]", b)
        self.assertIn('banks = ["SAB"]', b)
        self.assertIn("can_refresh = false", b)
        self.assertNotIn("LongPassword12", b)
        with self.assertRaises(ValueError):
            core.build_user_block("a b", "LongPassword12", [])
        with self.assertRaises(ValueError):
            core.build_user_block("ok", "short", [])
        try:
            import tomllib
            t = tomllib.loads(b)["users"]["sup2"]
            self.assertTrue(core.verify_user({"sup2": t}, "sup2", "LongPassword12"))
        except ImportError:
            pass


class Slots(unittest.TestCase):
    def test_slot(self):
        tz = core.TZ
        f = lambda y, m, d, h, mi: core.refresh_slot(dt.datetime(y, m, d, h, mi, tzinfo=tz), "06:00")
        self.assertEqual(f(2026, 12, 11, 5, 59), "2026-12-10 06:00")
        self.assertEqual(f(2026, 12, 11, 6, 0), "2026-12-11 06:00")
        self.assertEqual(f(2026, 12, 11, 23, 59), "2026-12-11 06:00")
        # توقيت تاني (UTC) لازم يتحول للرياض: 02:30 UTC = 05:30 الرياض
        utc = dt.datetime(2026, 12, 11, 2, 30, tzinfo=dt.timezone.utc)
        self.assertEqual(core.refresh_slot(utc, "06:00"), "2026-12-10 06:00")
        self.assertEqual(core.refresh_slot(dt.datetime(2026, 12, 11, 12, 0, tzinfo=tz), "bad"), "2026-12-11 06:00")


class Interval(unittest.TestCase):
    def test_15min(self):
        f = lambda h, m: core.interval_slot(dt.datetime(2026, 12, 11, h, m, tzinfo=core.TZ), 15)
        self.assertEqual(f(12, 0), "2026-12-11 12:00")
        self.assertEqual(f(12, 14), "2026-12-11 12:00")
        self.assertEqual(f(12, 15), "2026-12-11 12:15")
        self.assertEqual(f(23, 59), "2026-12-11 23:45")
        self.assertEqual(f(0, 3), "2026-12-11 00:00")
        utc = dt.datetime(2026, 12, 11, 9, 20, tzinfo=dt.timezone.utc)      # 12:20 الرياض
        self.assertEqual(core.interval_slot(utc, 15), "2026-12-11 12:15")


class Columns(unittest.TestCase):
    H = ["Debitor", "Net Amount", "Amount", "Assign Date", "Debitor Phone", "Main State", "Claim/التمويل-Product",
         "تصنيف فئة عمر الدين - التمويل", "حالة العميل القانونية - التمويل", "التمويل - CUST EMPLOYER", "Junk", "Junk2"]

    def test_detect(self):
        d = core.detect_columns(self.H)
        self.assertTrue(all(d[k] is not None for k in d), d)
        self.assertEqual(self.H[d["net"]], "Net Amount")
        self.assertEqual(self.H[d["amt"]], "Amount")      # مش Net Amount

    def test_prune_keeps_needed(self):
        k = core.pick_columns(self.H, True)
        self.assertNotIn(10, k)
        self.assertNotIn(11, k)
        self.assertEqual(len(k), 10)
        self.assertEqual(core.pick_columns(self.H, False), list(range(12)))

    def test_prune_keeps_varied_report_column_names(self):
        H = ["Debitor", "Net Amount", "Follow-up Last Date", "Followup Due Date", "Sales  Team", "Sales Person", "Junk", "Junk2"]
        self.assertEqual(core.pick_columns(H, True), [0, 1, 2, 3, 4, 5])

    def test_missing(self):
        w, e = core.check_columns(["Debitor", "Foo"])
        self.assertTrue(e)       # Net Amount ناقص
        w, e = core.check_columns(["Debitor", "Net Amount"])
        self.assertFalse(e)
        self.assertTrue(w)


class Pull(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fake = mo.FakeOdoo()
        cls.srv, cls.url = mo.serve(cls.fake)

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def test_full_pull_rib(self):
        seen = []
        res = core.pull_bank(cfg(self.url), "RIB", prune=False, progress=lambda n, t: seen.append((n, t)))
        cols, rows = decode(res)
        self.assertEqual(res["rows"], 2500)
        self.assertEqual(len(rows), 2500)
        self.assertEqual(seen[-1], (2500, 2500))
        self.assertEqual(cols[0], "Debitor")
        self.assertIn("Claim/التمويل-Product", cols)           # عنوان العمود المرتبط زي Export اليدوي
        self.assertIn("Portfolio Type/Name", cols)
        self.assertTrue(all(r[cols.index("Portfolio Type/Name")] == "RIB" for r in rows))   # مفيش اختلاط بنوك
        self.assertEqual(rows[0][cols.index("Debitor")], "عميل 1")
        self.assertEqual(rows[-1][cols.index("Debitor")], "عميل 2500")
        self.assertAlmostEqual(sum(r[cols.index("Net Amount")] for r in rows), sum(1000.5 + i for i in range(1, 2501)), 4)

    def test_sab_isolated(self):
        res = core.pull_bank(cfg(self.url), "SAB", prune=True)
        cols, rows = decode(res)
        self.assertEqual(res["rows"], 40)
        self.assertLess(res["columns"], res["all_columns"])
        self.assertNotIn("Internal Note", cols)

    def test_limit(self):
        res = core.pull_bank(cfg(self.url), "RIB", limit=77)
        self.assertEqual(res["rows"], 77)

    def test_bad_key_and_scrub(self):
        with self.assertRaises(core.OdooError) as c:
            core.pull_bank(cfg(self.url, key="wrong-secret-key"), "RIB")
        self.assertNotIn("wrong-secret-key", str(c.exception))

    def test_unknown_bank(self):
        with self.assertRaises(core.OdooError):
            core.pull_bank(cfg(self.url), "XYZ")

    def test_missing_config(self):
        with self.assertRaises(core.OdooError):
            core.OdooClient({"url": self.url})

    def test_unreachable(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        with self.assertRaises(core.OdooError):
            core.pull_bank(cfg("http://127.0.0.1:%d" % port), "RIB", timeout=2)

    def _flaky_client(self, url, fails):
        """بيقلّد انقطاع الشبكة: أول `fails` طلبات export_data بتفشل بـ timeout."""
        import xmlrpc.client
        state = {"left": fails}

        class P:
            def __init__(s, path):
                s.p = xmlrpc.client.ServerProxy(url + path, allow_none=True)

            def authenticate(s, *a):
                return s.p.authenticate(*a)

            def execute_kw(s, db, uid, key, model, method, args, kw):
                if method == "export_data" and state["left"] > 0:
                    state["left"] -= 1
                    raise socket.timeout("simulated")
                return s.p.execute_kw(db, uid, key, model, method, args, kw)
        return core.OdooClient(cfg(url), proxy_factory=P)

    def test_retry_recovers(self):
        res = core.pull_bank(None, "SAB", client=self._flaky_client(self.url, 2))
        self.assertEqual(res["rows"], 40)

    def test_retry_gives_up(self):
        with self.assertRaises(core.OdooError):
            core.pull_bank(None, "SAB", client=self._flaky_client(self.url, 99))

    def test_template_missing_net_amount(self):
        f = mo.FakeOdoo(n_rib=5, template_paths=["debitor", "main_state", "lead_type_id/name"])
        srv, url = mo.serve(f)
        try:
            with self.assertRaises(core.OdooError) as c:
                core.pull_bank(cfg(url), "RIB")
            self.assertIn("Net Amount", str(c.exception))
        finally:
            srv.shutdown()

    def test_incomplete_data_rejected(self):
        f = mo.FakeOdoo(n_rib=30)
        orig = f.execute_kw

        def short(db, uid, key, model, method, args, kw=None):
            r = orig(db, uid, key, model, method, args, kw)
            if method == "export_data":
                r["datas"] = r["datas"][:-1]
            return r
        f.execute_kw = short
        srv, url = mo.serve(f)
        try:
            with self.assertRaises(core.OdooError) as c:
                core.pull_bank(cfg(url), "RIB")
            self.assertIn("ناقصة", str(c.exception))
        finally:
            srv.shutdown()

    def test_preflight(self):
        r = core.preflight(cfg(self.url), ["RIB", "SAB", "NOPE"])
        self.assertTrue(r[0]["ok"] and r[0]["records"] == 2500)
        self.assertTrue(r[1]["ok"] and r[1]["records"] == 40)
        self.assertFalse(r[2]["ok"])


class Kinds(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fake = mo.FakeOdoo(n_rib=20, n_sab=7)
        cls.srv, cls.url = mo.serve(cls.fake)

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def test_payments_all_and_window(self):
        r = core.pull_bank(cfg(self.url), "RIB", kind="pay")
        cols, rows = decode(r)
        self.assertEqual((r["rows"], cols[:3]), (60, ["Payment", "Date of Receipt", "Collected By"]))
        r30 = core.pull_bank(cfg(self.url), "RIB", kind="pay", days=10)
        self.assertEqual(r30["rows"], 11)                    # اليوم + آخر 10 أيام

    def test_activity_window_and_banks_isolated(self):
        r = core.pull_bank(cfg(self.url), "SAB", kind="act", days=5)
        cols, rows = decode(r)
        self.assertEqual(r["rows"], 6)
        self.assertEqual(cols[0], "Created on")

    def test_tz_context_sent(self):
        core.pull_bank(cfg(self.url), "SAB", kind="act", days=1, tz="Asia/Riyadh")
        self.assertEqual(self.fake.last_context, {"tz": "Asia/Riyadh"})

    def test_type_ids_override(self):
        r = core.pull_bank(cfg(self.url), "SAB", kind="pf", type_ids=[1])      # ندّي ids بتاعة RIB صراحةً
        self.assertEqual(r["rows"], 20)

    def test_empty_window_is_warning_not_error(self):
        f = mo.FakeOdoo(n_rib=3)
        f.pays = []
        srv, url = mo.serve(f)
        try:
            r = core.pull_bank(cfg(url), "RIB", kind="pay", days=5)
            self.assertEqual(r["rows"], 0)
            self.assertTrue(r["warnings"])
        finally:
            srv.shutdown()

    def test_missing_template_lists_available(self):
        with self.assertRaises(core.OdooError) as ctx:
            core.pull_bank(cfg(self.url), "RIB", kind="act", template="NOPE")
        msg = str(ctx.exception)
        self.assertIn("NOPE", msg)
        self.assertIn("RIB", msg)        # القوالب الموجودة بتظهر في الرسالة

    def test_custom_template_name(self):
        r = core.pull_bank(cfg(self.url), "RIB", kind="pay", template="SAB", days=3)     # قالب باسم مختلف عن البنك
        self.assertEqual(r["rows"], 4)

    def test_payments_date_range(self):
        import datetime as d
        day = (mo.riyadh_today() - d.timedelta(days=5)).isoformat()
        r = core.pull_bank(cfg(self.url), "RIB", kind="pay", date_from=day, date_to=day)
        self.assertEqual(r["rows"], 1)
        self.assertIn("→", r["range"])
        a = (mo.riyadh_today() - d.timedelta(days=9)).isoformat()
        b = (mo.riyadh_today() - d.timedelta(days=5)).isoformat()
        self.assertEqual(core.pull_bank(cfg(self.url), "SAB", kind="pay", date_from=a, date_to=b)["rows"], 5)
        self.assertEqual(core.pull_bank(cfg(self.url), "SAB", kind="pay", date_from=b)["rows"], 6)     # من تاريخ فقط

    def test_activity_date_range_uses_company_timezone(self):
        import datetime as d
        day = (mo.riyadh_today() - d.timedelta(days=3)).isoformat()
        r = core.pull_bank(cfg(self.url), "RIB", kind="act", date_from=day, date_to=day, tz="Asia/Riyadh")
        self.assertEqual(r["rows"], 1)
        conds = self.fake.last_domain[1:]
        self.assertTrue(conds[0][2].endswith("21:00:00"))          # 00:00 بتوقيت الرياض = 21:00 UTC اليوم اللي قبله

    def test_range_validation(self):
        with self.assertRaises(core.OdooError):
            core.pull_bank(cfg(self.url), "RIB", kind="pay", date_from="2026-12-10", date_to="2026-12-01")

    def test_template_name_case_insensitive(self):
        r = core.pull_bank(cfg(self.url), "RIB", kind="pay", template="rib", days=2)
        self.assertEqual(r["rows"], 3)

    def test_custom_range_cache_keeps_only_latest(self):
        def pull(odoo, bank, **kw):
            return {"rows": 1, "seconds": 0, "updated": "x", "range": "r"}
        h = core.Hub(pull_fn=pull)
        for rg in ("a..b", "c..d"):
            k = ("RIB", 0, "pay", rg)
            h.start(k, {}, "s", "u", date_from="2026-01-01")
            end = time.time() + 5
            while h.running(k) and time.time() < end:
                time.sleep(0.02)
        self.assertIsNone(h.entry(("RIB", 0, "pay", "a..b")))
        self.assertIsNotNone(h.entry(("RIB", 0, "pay", "c..d")))

    def test_list_templates(self):
        d = core.list_templates(cfg(self.url))
        self.assertEqual(set(d), {"pf", "pay", "act"})
        self.assertEqual([x["name"] for x in d["pay"]], ["RIB", "SAB"])
        self.assertTrue(all(x["fields"] > 0 for x in d["act"]))

    def test_result_reports_template_used(self):
        r = core.pull_bank(cfg(self.url), "RIB", kind="pay", template="SAB", days=1)
        self.assertEqual(r["template"], "SAB")

    def test_custom_template_cache_keeps_latest(self):
        def pull(odoo, bank, **kw):
            return {"rows": 1, "seconds": 0, "updated": "x"}
        h = core.Hub(pull_fn=pull)
        for tp in ("A", "B"):
            k = ("RIB", 0, "pay", "", tp)
            h.start(k, {}, "s", "u", template=tp)
            end = time.time() + 5
            while h.running(k) and time.time() < end:
                time.sleep(0.02)
        self.assertIsNone(h.entry(("RIB", 0, "pay", "", "A")))
        self.assertIsNotNone(h.entry(("RIB", 0, "pay", "", "B")))

    def test_diagnose(self):
        d = core.diagnose(cfg(self.url), ["RIB", "SAB"])
        self.assertEqual({t["name"]: t["records"] for t in d["types"]}, {"RIB": 20, "SAB": 7})
        self.assertEqual([b["records"] for b in d["banks"]], [20, 7])
        self.assertTrue(d["banks"][0]["pay"].startswith("✅"))

    def test_reports_columns_survive_prune(self):
        H = ["Debitor", "Net Amount", "Follow up Due Date", "Follow up Last Date", "Sales Team", "Salesperson", "Junk", "Junk2"]
        k = core.pick_columns(H, True)
        self.assertEqual(k, [0, 1, 2, 3, 4, 5])


class HubTests(unittest.TestCase):
    def wait(self, hub, key, t=10):
        end = time.time() + t
        while hub.running(key) and time.time() < end:
            time.sleep(0.02)

    def test_success_and_failure_keeps_old(self):
        calls = {"n": 0}

        def pull(odoo, bank, limit=0, prune=True, progress=None, **kw):
            calls["n"] += 1
            progress(5, 10)
            if odoo.get("boom"):
                raise core.OdooError("فشل تجريبي")
            return {"rows": 10, "seconds": 0.1, "updated": "x"}
        h = core.Hub(pull_fn=pull, backoff_seconds=0.3)
        k = ("RIB", 0)
        self.assertTrue(h.start(k, {}, "s1", "u"))
        self.wait(h, k)
        self.assertEqual(h.entry(k)["slot"], "s1")
        self.assertEqual(h.job(k)["state"], "done")
        # فشل التحديث اللي بعده: البيانات القديمة تفضل
        h.start(k, {"boom": 1}, "s2", "u")
        self.wait(h, k)
        self.assertEqual(h.job(k)["state"], "error")
        self.assertEqual(h.entry(k)["slot"], "s1")
        self.assertFalse(h.should_auto_start(k))       # backoff
        time.sleep(0.35)
        self.assertTrue(h.should_auto_start(k))

    def test_no_double_start(self):
        import threading
        gate = threading.Event()

        def pull(odoo, bank, limit=0, prune=True, progress=None, **kw):
            gate.wait(5)
            return {"rows": 1, "seconds": 0, "updated": "x"}
        h = core.Hub(pull_fn=pull)
        k = ("SAB", 0)
        self.assertTrue(h.start(k, {}, "s", "a"))
        self.assertFalse(h.start(k, {}, "s", "b"))
        gate.set()
        self.wait(h, k)
        self.assertEqual(h.job(k)["by"], "a")

    def test_test_sample_does_not_touch_production(self):
        def pull(odoo, bank, limit=0, prune=True, progress=None, **kw):
            return {"rows": limit or 1000, "seconds": 0, "updated": "x"}
        h = core.Hub(pull_fn=pull)
        for k in (("RIB", 0), ("RIB", 100), ("RIB", 200)):
            h.start(k, {}, "s", "u")
            self.wait(h, k)
        self.assertEqual(h.entry(("RIB", 0))["result"]["rows"], 1000)
        self.assertIsNone(h.entry(("RIB", 100)))              # العينة القديمة اتشالت
        self.assertEqual(h.entry(("RIB", 200))["result"]["rows"], 200)

    def test_lockout(self):
        h = core.Hub()
        for _ in range(5):
            h.login_failed("Ali")
        self.assertGreater(h.locked_for("ali"), 200)
        h.login_ok("ali")
        self.assertEqual(h.locked_for("ali"), 0)

    def test_unexpected_error_is_hidden(self):
        def pull(*a, **k):
            raise RuntimeError("secret-api-key-xyz")
        h = core.Hub(pull_fn=pull)
        k = ("RIB", 0)
        h.start(k, {}, "s", "u")
        self.wait(h, k)
        self.assertNotIn("secret-api-key-xyz", h.job(k)["error"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
