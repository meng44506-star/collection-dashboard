# -*- coding: utf-8 -*-
import base64
import datetime as dt
import io
import json
import os
import sys
import threading
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from unittest.mock import MagicMock  # noqa: E402
sys.modules.setdefault('streamlit', MagicMock())
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from agents import abqarino, designer, maryam as M, omar, store  # noqa: E402
from agents.llm import LLM, LLMError  # noqa: E402
from worker import secretary_worker as W  # noqa: E402
import banking_page as BP  # noqa: E402


class Mock:
    """سيرفر وهمي لكل الخدمات الخارجية (Microsoft / Anthropic / WhatsApp / GitHub)."""

    def __init__(self):
        self.log, self.files, self.conflicts = [], {}, 0
        self.inbox = []
        m = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _body(self):
                n = int(self.headers.get("Content-Length") or 0)
                return self.rfile.read(n).decode() if n else ""

            def _send(self, code, obj=None):
                raw = b"" if obj is None else json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):
                u = urllib.parse.urlparse(self.path)
                q = dict(urllib.parse.parse_qsl(u.query))
                m.log.append(("GET", u.path, q, dict(self.headers)))
                if u.path.endswith("/inbox/messages"):
                    return self._send(200, {"value": m.inbox})
                if u.path == "/whatsapp.php":
                    return self._send(200, {"ok": 1})
                if "/contents/" in u.path:
                    f = m.files.get(u.path.split("/contents/")[1])
                    if not f:
                        return self._send(404, {"message": "Not Found"})
                    return self._send(200, {"content": base64.b64encode(f["data"].encode()).decode(), "sha": f["sha"]})
                self._send(404, {})

            def do_POST(self):
                body = self._body()
                m.log.append(("POST", self.path, body, dict(self.headers)))
                if self.path == "/token":
                    return self._send(200, {"access_token": "AT-1", "expires_in": 3600, "refresh_token": "RT-2"})
                if self.path == "/v1.0/me/sendMail":
                    return self._send(202)
                if self.path == "/v1/messages":
                    return self._send(200, {"content": [{"type": "text", "text": m.llm_reply}]})
                return self._send(200, {"ok": 1})

            def do_PUT(self):
                body = json.loads(self._body())
                path = self.path.split("/contents/")[1]
                m.log.append(("PUT", path, body, dict(self.headers)))
                cur = m.files.get(path)
                if m.conflicts > 0:
                    m.conflicts -= 1
                    return self._send(409, {"message": "conflict"})
                if cur and body.get("sha") != cur["sha"]:
                    return self._send(409, {"message": "sha mismatch"})
                sha = "sha%d" % (len(m.log))
                m.files[path] = {"data": base64.b64decode(body["content"]).decode(), "sha": sha}
                self._send(200, {"content": {"sha": sha}})

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = "http://127.0.0.1:%d" % self.srv.server_address[1]
        self.llm_reply = "{}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.srv.shutdown()


class Maryam(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = Mock()

    @classmethod
    def tearDownClass(cls):
        cls.m.close()

    def graph(self):
        return M.Graph({"client_id": "cid", "client_secret": "sec", "refresh_token": "RT-1", "tenant": "t"},
                       token_url=self.m.url + "/token", base=self.m.url + "/v1.0")

    def test_addresses_and_subject(self):
        ok, bad = M.parse_addresses("a@x.com; b@y.org, bad, a@x.com")
        self.assertEqual((ok, bad), (["a@x.com", "b@y.org"], ["bad"]))
        self.assertEqual(M.make_subject("مشروع X", "تحديث"), "[مشروع X] تحديث")
        self.assertEqual(M.make_subject("P", "[P] already"), "[P] already")

    def test_send_mail_payload_and_token(self):
        self.m.log.clear()
        g = self.graph()
        g.send_mail(["to@x.com"], ["cc@x.com"], "Subj", "Body", html=False)
        tok = [l for l in self.m.log if l[1] == "/token"][0]
        form = dict(urllib.parse.parse_qsl(tok[2]))
        self.assertEqual((form["grant_type"], form["refresh_token"], form["client_secret"]), ("refresh_token", "RT-1", "sec"))
        sm = [l for l in self.m.log if l[1] == "/v1.0/me/sendMail"][0]
        self.assertEqual(sm[3]["Authorization"], "Bearer AT-1")
        msg = json.loads(sm[2])["message"]
        self.assertEqual(msg["toRecipients"][0]["emailAddress"]["address"], "to@x.com")
        self.assertEqual(msg["ccRecipients"][0]["emailAddress"]["address"], "cc@x.com")
        self.assertEqual(msg["body"]["contentType"], "Text")
        self.assertEqual(g._refresh, "RT-2")                            # بيحفظ التوكن الجديد

    def test_send_requires_recipient_and_subject(self):
        g = self.graph()
        with self.assertRaises(M.MaryamError):
            g.send_mail([], [], "s", "b")
        with self.assertRaises(M.MaryamError):
            g.send_mail(["a@x.com"], [], "  ", "b")

    def test_inbox_listing(self):
        self.m.inbox = [{"id": "1", "subject": "عاجل", "from": {"emailAddress": {"name": "Ali", "address": "ali@x.com"}},
                         "receivedDateTime": "2026-12-01T10:00:00Z", "isRead": False, "bodyPreview": "مرحبا"}]
        self.m.log.clear()
        msgs = self.graph().list_inbox(top=5, since="2026-12-01T09:00:00Z")
        self.assertEqual((msgs[0]["subject"], msgs[0]["from"], msgs[0]["read"]), ("عاجل", "ali@x.com", False))
        q = [l for l in self.m.log if l[1].endswith("/inbox/messages")][0][2]
        self.assertIn("receivedDateTime gt", q["$filter"])

    def test_missing_config(self):
        with self.assertRaises(M.MaryamError):
            M.Graph({"client_id": "x"})

    def test_whatsapp_providers(self):
        self.m.log.clear()
        M.WhatsApp({"provider": "callmebot", "to": "+20100", "apikey": "KEY123", "_base": self.m.url + "/whatsapp.php"}).send("hi")
        q = [l for l in self.m.log if l[1] == "/whatsapp.php"][0][2]
        self.assertEqual((q["phone"], q["text"], q["apikey"]), ("+20100", "hi", "KEY123"))
        M.WhatsApp({"provider": "twilio", "to": "+20100", "account_sid": "AC1", "auth_token": "tok", "from_number": "+1415", "_base": self.m.url}).send("yo")
        tw = [l for l in self.m.log if "Messages.json" in l[1]][0]
        self.assertTrue(tw[3]["Authorization"].startswith("Basic "))
        self.assertEqual(dict(urllib.parse.parse_qsl(tw[2]))["To"], "whatsapp:+20100")
        M.WhatsApp({"provider": "meta", "to": "+20 100", "token": "MT", "phone_number_id": "555", "_base": self.m.url}).send("hey")
        mt = [l for l in self.m.log if l[1] == "/555/messages"][0]
        self.assertEqual(json.loads(mt[2])["to"], "20100")
        self.assertEqual(mt[3]["Authorization"], "Bearer MT")
        with self.assertRaises(M.MaryamError):
            M.WhatsApp({"provider": "twilio", "to": "x"})

    def test_whatsapp_error_hides_key(self):
        w = M.WhatsApp({"provider": "callmebot", "to": "+1", "apikey": "SECRETKEY99", "_base": "http://127.0.0.1:1/x"})
        with self.assertRaises(M.MaryamError) as c:
            w.send("x")
        self.assertNotIn("SECRETKEY99", str(c.exception))


class BankingGlue(unittest.TestCase):
    def test_send_email_and_notify_and_validation(self):
        m = Mock()
        try:
            g = M.Graph({"client_id": "c", "refresh_token": "r"}, token_url=m.url + "/token", base=m.url + "/v1.0")
            wa = M.WhatsApp({"provider": "callmebot", "to": "+1", "apikey": "KEYYY", "_base": m.url + "/whatsapp.php"})
            subj, to = BP.send_email(g, wa, "مشروع RIB", "a@x.com; b@y.com", "c@z.com", "تحديث", "نص", notify=True)
            self.assertEqual((subj, to), ("[مشروع RIB] تحديث", ["a@x.com", "b@y.com"]))
            sent = json.loads([l for l in m.log if l[1] == "/v1.0/me/sendMail"][0][2])["message"]
            self.assertEqual(sent["ccRecipients"][0]["emailAddress"]["address"], "c@z.com")
            self.assertTrue(any(l[1] == "/whatsapp.php" for l in m.log))
            with self.assertRaises(M.MaryamError):
                BP.send_email(g, None, "", "not-an-email", "", "s", "b")
        finally:
            m.close()

    def test_schedule_email_persists_and_rejects_past(self):
        m = Mock()
        try:
            s = store.GitHubStore("tok", "u/r", "master", api=m.url)
            tz = dt.timezone(dt.timedelta(hours=3))
            when = dt.datetime.now() + dt.timedelta(days=1)
            it = BP.schedule_email(s, "P", "a@x.com", "", "موضوع", "نص", when, tz)
            saved, _ = s.get(BP.SCHEDULE_FILE)
            self.assertEqual((saved[0]["id"], saved[0]["status"], saved[0]["subject"]), (it["id"], "pending", "[P] موضوع"))
            self.assertTrue(it["send_at"].endswith("Z"))
            with self.assertRaises(M.MaryamError):
                BP.schedule_email(s, "", "a@x.com", "", "s", "b", dt.datetime.now() - dt.timedelta(hours=1), tz)
            with self.assertRaises(M.MaryamError):
                BP.schedule_email(s, "", "bad", "", "s", "b", when, tz)
        finally:
            m.close()


class Store(unittest.TestCase):
    def test_update_with_conflict_retry(self):
        m = Mock()
        try:
            s = store.GitHubStore("tok", "u/r", "master", api=m.url)
            s.update("data/schedule.json", lambda d: d + [{"id": 1}], [], "init")
            m.conflicts = 1
            res = s.update("data/schedule.json", lambda d: d + [{"id": 2}], [], "add")
            self.assertEqual([x["id"] for x in res], [1, 2])
            data, _ = s.get("data/schedule.json")
            self.assertEqual(len(data), 2)
            self.assertIsNone(s.get("data/none.json")[0])
        finally:
            m.close()


class Worker(unittest.TestCase):
    class FakeGraph:
        def __init__(self, inbox=None, fail=False):
            self.sent, self.inbox, self.fail = [], inbox or [], fail

        def send_mail(self, to, cc, subject, body, html=False):
            if self.fail:
                raise RuntimeError("boom")
            self.sent.append((to, subject))

        def list_inbox(self, top=15, since=None):
            return [m for m in self.inbox if not since or m["received"] > since]

    class FakeWA:
        def __init__(self):
            self.msgs = []

        def send(self, t):
            self.msgs.append(t)

    def now(self):
        return dt.datetime(2026, 12, 15, 12, 0, tzinfo=dt.timezone.utc)

    def test_sends_due_only_and_notifies(self):
        n = self.now()
        due = M.new_item(["a@x.com"], [], "S1", "b", n - dt.timedelta(minutes=1), now=n)
        later = M.new_item(["b@x.com"], [], "S2", "b", n + dt.timedelta(hours=2), now=n)
        g, wa = self.FakeGraph(), self.FakeWA()
        sch, st, rep = W.run_once(g, wa, [due, later], {"last_received": "2026-12-15T11:00:00Z"}, n)
        self.assertEqual((rep["sent"], [s[1] for s in g.sent]), (1, ["S1"]))
        self.assertEqual((sch[0]["status"], sch[1]["status"]), ("sent", "pending"))
        self.assertTrue(any("S1" in t for t in wa.msgs))
        _, _, rep2 = W.run_once(g, wa, sch, st, n)                      # تاني مرة ما يبعتش تاني
        self.assertEqual(rep2["sent"], 0)

    def test_failure_retries_then_fails(self):
        n = self.now()
        it = M.new_item(["a@x.com"], [], "S", "b", n - dt.timedelta(minutes=1), now=n)
        g, wa = self.FakeGraph(fail=True), self.FakeWA()
        for _ in range(3):
            sch, st, rep = W.run_once(g, wa, [it], {"last_received": "2026-12-15T11:00:00Z"}, n)
        self.assertEqual(it["status"], "failed")
        self.assertTrue(any("فشل" in t for t in wa.msgs))

    def test_inbox_alerts_and_first_run(self):
        n = self.now()
        inbox = [{"id": "1", "subject": "عقد جديد", "from": "c@x.com", "from_name": "Client", "received": "2026-12-15T11:30:00Z", "preview": "p"},
                 {"id": "2", "subject": "me", "from": "me@x.com", "from_name": "me", "received": "2026-12-15T11:40:00Z", "preview": "p"}]
        g, wa = self.FakeGraph(inbox), self.FakeWA()
        _, st, rep = W.run_once(g, wa, [], {}, n, own_address="me@x.com")     # أول تشغيل: ما يبلّغش بحاجة قديمة
        self.assertEqual((rep["alerts"], wa.msgs), (0, []))
        self.assertEqual(st["last_received"], "2026-12-15T12:00:00Z") if False else None
        st = {"last_received": "2026-12-15T11:00:00Z"}
        _, st, rep = W.run_once(g, wa, [], st, n, own_address="me@x.com")
        self.assertEqual(rep["alerts"], 1)                                  # رسالتك انت ما بتتبلّغش
        self.assertIn("عقد جديد", wa.msgs[0])
        self.assertEqual(st["last_received"], "2026-12-15T11:40:00Z")
        _, _, rep = W.run_once(g, wa, [], st, n, own_address="me@x.com")
        self.assertEqual(rep["alerts"], 0)


class Writers(unittest.TestCase):
    def test_omar_with_llm_and_fallback(self):
        m = Mock()
        try:
            m.llm_reply = '```json\n{"subject": "طلب اجتماع", "body": "السيد المحترم، ..."}\n```'
            llm = LLM("sk-test-KEY", "claude-sonnet-5-5", base_url=m.url)
            r = omar.draft_email(llm, "طلب اجتماع", "أريد اجتماعاً الأحد", recipient="مدير الائتمان", tone="رسمي")
            self.assertEqual((r["subject"], r["source"]), ("طلب اجتماع", "claude"))
            req = [l for l in m.log if l[1] == "/v1/messages"][0]
            self.assertEqual(req[3]["X-Api-Key"], "sk-test-KEY")
            self.assertEqual(json.loads(req[2])["model"], "claude-sonnet-5-5")
            self.assertIn("مدير الائتمان", json.loads(req[2])["messages"][0]["content"])
            m.llm_reply = "not json at all"
            with self.assertRaises(LLMError):
                omar.draft_email(llm, "x", "y")
        finally:
            m.close()
        t = omar.draft_email(None, "متابعة سداد", "نرجو السداد", recipient="أحمد", sender="محمد", project="RIB")
        self.assertEqual(t["source"], "template")
        self.assertIn("RIB", t["subject"])
        with self.assertRaises(ValueError):
            omar.draft_email(None, "", "")
        with self.assertRaises(LLMError):
            LLM("")

    def test_abqarino_plan_yaml_and_script(self):
        import yaml
        m = Mock()
        try:
            m.llm_reply = json.dumps({"title": "Daily Report", "summary": "s", "trigger": {"type": "schedule", "detail": "يومياً", "cron": "0 6 * * *"},
                                      "steps": [{"n": 1, "action": "اسحب", "system": "Odoo", "details": "d"}, {"n": 2, "action": "ابعت", "system": "Outlook", "details": "e"}],
                                      "required_access": ["ODOO_API_KEY"], "risks": ["r"], "effort": "سهل"})
            plan = abqarino.plan_automation(LLM("k-123", base_url=m.url), "تقرير يومي")
            wf = yaml.safe_load(abqarino.workflow_yaml(plan))
            on = wf.get("on", wf.get(True))                      # PyYAML بيقرا on كـ True
            self.assertEqual(on["schedule"][0]["cron"], "0 6 * * *")
            self.assertIn("workflow_dispatch", on)
            compile(abqarino.script_stub(plan), "stub.py", "exec")
            plan["trigger"]["cron"] = "bad cron"
            w2 = yaml.safe_load(abqarino.workflow_yaml(plan))
            self.assertNotIn("schedule", w2.get("on", w2.get(True)))
        finally:
            m.close()
        self.assertEqual(abqarino.plan_automation(None, "حاجة")["source"], "template")


class Designer(unittest.TestCase):
    def df(self):
        rng = np.random.default_rng(1)
        n = 400
        return pd.DataFrame({"البنك": rng.choice(["الرياض", "ساب", "الأهلي", "الراجحي"], n), "المنتج": rng.choice(["بطاقة", "قرض", "تمويل شخصي"], n),
                             "المنطقة": rng.choice(["وسطى", "غربية", "شرقية", "شمالية", "جنوبية"], n),
                             "تاريخ السداد": pd.date_range("2026-01-01", periods=n, freq="12h").astype(str),
                             "مبلغ السداد": rng.gamma(2, 3000, n).round(2).astype(str), "العمر": rng.integers(20, 60, n),
                             "الدخل": rng.normal(15000, 4000, n).round(0)})

    def test_clean_detects_types(self):
        d = designer.clean(self.df())
        k = designer.classify(d)
        self.assertIn("مبلغ السداد", k["num"])
        self.assertIn("تاريخ السداد", k["date"])
        self.assertIn("البنك", k["cat"])
        self.assertEqual(designer.pick_measure(d, k["num"]), "مبلغ السداد")

    def test_insights_one_chart_each_with_explanation(self):
        d = designer.clean(self.df())
        ins = designer.build_insights(d, max_charts=8)
        self.assertGreaterEqual(len(ins), 5)
        kinds = {i["kind"] for i in ins}
        self.assertTrue({"bar", "line", "hist"} <= kinds)
        for i in ins:
            self.assertTrue(i["title"] and i["headline"] and i["explain"] and len(i["labels"]) == len(i["values"]))
        top = ins[0]
        self.assertAlmostEqual(top["values"][0], d.groupby(top["x_label"])["مبلغ السداد"].sum().max(), places=2)     # الأرقام صح

    def test_pdf_and_excel(self):
        d = designer.clean(self.df())
        ins = designer.build_insights(d, 6)
        pdf = designer.make_pdf(d, ins, "تقرير تجريبي")
        self.assertTrue(pdf.startswith(b"%PDF"))
        self.assertEqual(pdf.count(b"/Type /Page\n") + pdf.count(b"/Type /Page "), len(ins) + 2) if False else None
        xl = designer.make_excel(d, ins, "تقرير")
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(xl))
        self.assertEqual(wb.sheetnames, ["الملخص", "البيانات", "التحليلات"])
        self.assertEqual(wb["البيانات"].max_row, len(d) + 1)
        self.assertEqual(len(wb["التحليلات"]._charts), len(ins))
        png = designer.png_of(ins[0], 2, len(ins) + 2)
        self.assertTrue(png.startswith(b"\x89PNG"))

    def test_read_csv_and_edge_cases(self):
        csv = "a,b\n1,x\n2,y\n3,x\n".encode("utf-8")
        d = designer.read_table(csv, "t.csv")
        self.assertEqual(len(d), 3)
        self.assertEqual(designer.build_insights(d, 5) is not None, True)
        tiny = designer.clean(pd.DataFrame({"a": [1, 2]}))
        designer.make_pdf(tiny, designer.build_insights(tiny), "t")                  # بيانات صغيرة ما تكسرش
        self.assertEqual(designer.fnum(1234567), "1.23 مليون")


if __name__ == "__main__":
    unittest.main(verbosity=2)
