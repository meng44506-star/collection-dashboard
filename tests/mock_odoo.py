# -*- coding: utf-8 -*-
"""سيرفر Odoo تجريبي (XML-RPC) بيقلّد الدوال اللي التطبيق بيستخدمها، للاختبار بدون Odoo حقيقي."""
import threading
import xmlrpc.client
from xmlrpc.server import SimpleXMLRPCRequestHandler, SimpleXMLRPCServer

import datetime as _dt


def riyadh_today():
    return _dt.datetime.now(_dt.timezone(_dt.timedelta(hours=3))).date()


API_KEY = "test-key-123"
DB, LOGIN = "testdb", "dashboard_reader"

LEAD_FIELDS = {
    "debitor": {"string": "Debitor", "type": "char"},
    "net_amount": {"string": "Net Amount", "type": "float"},
    "amount": {"string": "Amount", "type": "float"},
    "assign_date": {"string": "Assign Date", "type": "date"},
    "debitor_phone": {"string": "Debitor Phone", "type": "char"},
    "main_state": {"string": "Main State", "type": "char"},
    "product_id": {"string": "Claim", "type": "many2one", "relation": "claim.product"},
    "note": {"string": "Internal Note", "type": "char"},
    "lead_type_id": {"string": "Portfolio Type", "type": "many2one", "relation": "res.lead.type"},
    "age_class": {"string": "تصنيف فئة عمر الدين - التمويل", "type": "char"},
    "legal_state": {"string": "حالة العميل القانونية - التمويل", "type": "char"},
    "employer": {"string": "التمويل - CUST EMPLOYER", "type": "char"},
}
PRODUCT_FIELDS = {"name": {"string": "التمويل-Product", "type": "char"}, "id": {"string": "ID", "type": "integer"}}


PAY_FIELDS = {"pay": {"string": "Payment", "type": "float"}, "rdate": {"string": "Date of Receipt", "type": "date"},
              "by": {"string": "Collected By", "type": "char"}, "deb": {"string": "Debitor", "type": "char"},
              "lead_type_id": {"string": "Portfolio Type", "type": "many2one", "relation": "res.lead.type"}}
ACT_FIELDS = {"on": {"string": "Created on", "type": "datetime"}, "by": {"string": "Created by", "type": "char"},
              "nt": {"string": "Notes", "type": "char"}, "deb": {"string": "Debtor", "type": "char"},
              "lead_type_id": {"string": "Portfolio Type", "type": "many2one", "relation": "res.lead.type"}}
PAY_PATHS = ["pay", "rdate", "by", "deb"]
ACT_PATHS = ["on", "by", "nt", "deb"]


class FakeOdoo:
    def __init__(self, n_rib=2500, n_sab=40, template_paths=None, fail_first=0):
        self.types = {1: "RIB", 2: "SAB"}
        self.leads = []
        i = 0
        for t, n in ((1, n_rib), (2, n_sab)):
            for k in range(n):
                i += 1
                self.leads.append({"id": i, "type": t, "debitor": "عميل %d" % i, "net_amount": 1000.5 + i, "amount": 2000.0 + i,
                                   "assign_date": "2026-01-%02d" % (1 + i % 28), "debitor_phone": "05%08d" % i,
                                   "main_state": ["واعد بالسداد", "", "تم السداد"][i % 3], "product": "منتج %d" % (i % 4),
                                   "note": "ملاحظة", "age": "A", "legal": "L", "emp": "E"})
        self.paths = template_paths or ["debitor", "net_amount", "amount", "assign_date", "debitor_phone", "main_state",
                                        "product_id/name", "note", "age_class", "legal_state", "employer", "lead_type_id/name"]
        self.exports = [{"id": 10, "name": "RIB", "resource": "crm.lead", "export_fields": [101 + k for k in range(len(self.paths))]},
                        {"id": 11, "name": "SAB", "resource": "crm.lead", "export_fields": [101 + k for k in range(len(self.paths))]},
                        {"id": 12, "name": "RIB", "resource": "request.collection", "export_fields": [201 + k for k in range(4)]},
                        {"id": 13, "name": "SAB", "resource": "request.collection", "export_fields": [201 + k for k in range(4)]},
                        {"id": 14, "name": "RIB", "resource": "debtor.followup", "export_fields": [301 + k for k in range(4)]},
                        {"id": 15, "name": "SAB", "resource": "debtor.followup", "export_fields": [301 + k for k in range(4)]}]
        # سدادات ونشاط: 60 يوم لكل بنك، يوم بيوم
        import datetime as _d
        today = riyadh_today()
        self.pays, self.acts = [], []
        for t in (1, 2):
            for k in range(60):
                day = today - _d.timedelta(days=k)
                self.pays.append({"type": t, "pay": 100.0 + k, "rdate": day.isoformat(), "by": "محصل %d" % (k % 3), "deb": "ع%d" % k})
                self.acts.append({"type": t, "on": day.isoformat() + " 10:%02d:00" % (k % 60), "by": "محصل %d" % (k % 3), "nt": "تم الاتصال", "deb": "ع%d" % k})
        for i, p in enumerate(self.pays):
            p["id"] = i + 1
        for i, a in enumerate(self.acts):
            a["id"] = i + 1
        self.fail_first = fail_first
        self.calls = []

    # ---------- RPC
    def authenticate(self, db, login, key, ctx):
        return 7 if (db, login, key) == (DB, LOGIN, API_KEY) else False

    def execute_kw(self, db, uid, key, model, method, args, kw=None):
        kw = kw or {}
        if (db, uid, key) != (DB, 7, API_KEY):
            raise xmlrpc.client.Fault(3, "Access Denied")
        self.calls.append((model, method))
        if self.fail_first > 0 and method == "export_data":
            self.fail_first -= 1
            raise OSError("simulated drop")
        if model == "ir.exports" and method == "search_read":
            dom = args[0]
            res = dom[0][2]
            op, name = (dom[1][1], dom[1][2]) if len(dom) > 1 else (None, None)
            if op == "=ilike":
                name = name.replace("\\_", "_").replace("\\%", "%").lower()
                ok = lambda e: e["name"].lower() == name
            else:
                ok = lambda e: name is None or e["name"] == name
            return [e for e in self.exports if e["resource"] == res and ok(e)][: kw.get("limit", 99)]
        if model == "ir.exports.line" and method == "read":
            def nm(i):
                return self.paths[i - 101] if i < 200 else PAY_PATHS[i - 201] if i < 300 else ACT_PATHS[i - 301]
            return [{"id": i, "name": nm(i)} for i in args[0]]
        if model == "crm.lead" and method == "fields_get":
            return LEAD_FIELDS
        if model == "claim.product" and method == "fields_get":
            return PRODUCT_FIELDS
        if model == "res.lead.type" and method == "fields_get":
            return {"name": {"string": "Name", "type": "char"}}
        if model == "res.lead.type" and method == "search_read":
            return [{"id": k, "name": v} for k, v in self.types.items()]
        if model == "res.lead.type" and method == "name_search":
            return [[k, v] for k, v in self.types.items() if v == args[0]]
        if model == "crm.lead" and method in ("search", "search_count"):
            tids = args[0][0][2]
            tids = tids if isinstance(tids, list) else [tids]
            ids = [l["id"] for l in self.leads if l["type"] in tids]
            if method == "search_count":
                return len(ids)
            return ids[: kw["limit"]] if kw.get("limit") else ids
        if model == "crm.lead" and method == "export_data":
            by = {l["id"]: l for l in self.leads}
            m = {"debitor": "debitor", "net_amount": "net_amount", "amount": "amount", "assign_date": "assign_date",
                 "debitor_phone": "debitor_phone", "main_state": "main_state", "product_id/name": "product", "note": "note",
                 "age_class": "age", "legal_state": "legal", "employer": "emp"}
            out = []
            for i in args[0]:
                l = by[i]
                out.append([self.types[l["type"]] if p == "lead_type_id/name" else l[m[p]] for p in args[1]])
            return {"datas": out}
        if model in ("request.collection", "debtor.followup"):
            pay = model == "request.collection"
            rows, F, P = (self.pays, PAY_FIELDS, PAY_PATHS) if pay else (self.acts, ACT_FIELDS, ACT_PATHS)
            if method == "fields_get":
                return F
            if method == "search":
                dom = args[0]
                tids = dom[0][2]
                key = "rdate" if pay else "on"
                self.last_domain = dom

                def okc(r):
                    for _f, op, val in dom[1:]:
                        if (op == ">=" and not r[key] >= val) or (op == "<=" and not r[key] <= val):
                            return False
                    return True
                ids = [r["id"] for r in rows if r["type"] in tids and okc(r)]
                return ids[: kw["limit"]] if kw.get("limit") else ids
            if method == "export_data":
                by = {r["id"]: r for r in rows}
                self.last_context = kw.get("context")
                return {"datas": [[by[i][p] for p in args[1]] for i in args[0]]}
        raise xmlrpc.client.Fault(1, "unknown %s.%s" % (model, method))


class _H(SimpleXMLRPCRequestHandler):
    rpc_paths = ("/xmlrpc/2/common", "/xmlrpc/2/object")


def serve(fake):
    srv = SimpleXMLRPCServer(("127.0.0.1", 0), requestHandler=_H, allow_none=True, logRequests=False)
    srv.register_function(fake.authenticate, "authenticate")
    srv.register_function(fake.execute_kw, "execute_kw")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, "http://127.0.0.1:%d" % srv.server_address[1]
