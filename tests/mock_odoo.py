# -*- coding: utf-8 -*-
"""سيرفر Odoo تجريبي (XML-RPC) بيقلّد الدوال اللي التطبيق بيستخدمها، للاختبار بدون Odoo حقيقي."""
import threading
import xmlrpc.client
from xmlrpc.server import SimpleXMLRPCRequestHandler, SimpleXMLRPCServer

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
                        {"id": 11, "name": "SAB", "resource": "crm.lead", "export_fields": [101 + k for k in range(len(self.paths))]}]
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
            name = args[0][1][2]
            return [e for e in self.exports if e["name"] == name][: kw.get("limit", 99)]
        if model == "ir.exports.line" and method == "read":
            return [{"id": i, "name": self.paths[i - 101]} for i in args[0]]
        if model == "crm.lead" and method == "fields_get":
            return LEAD_FIELDS
        if model == "claim.product" and method == "fields_get":
            return PRODUCT_FIELDS
        if model == "res.lead.type" and method == "fields_get":
            return {"name": {"string": "Name", "type": "char"}}
        if model == "res.lead.type" and method == "name_search":
            return [[k, v] for k, v in self.types.items() if v == args[0]]
        if model == "crm.lead" and method in ("search", "search_count"):
            tids = args[0][0][2]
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
        raise xmlrpc.client.Fault(1, "unknown %s.%s" % (model, method))


class _H(SimpleXMLRPCRequestHandler):
    rpc_paths = ("/xmlrpc/2/common", "/xmlrpc/2/object")


def serve(fake):
    srv = SimpleXMLRPCServer(("127.0.0.1", 0), requestHandler=_H, allow_none=True, logRequests=False)
    srv.register_function(fake.authenticate, "authenticate")
    srv.register_function(fake.execute_kw, "execute_kw")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, "http://127.0.0.1:%d" % srv.server_address[1]
